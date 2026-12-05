/* The Reef Code native shell — featherweight.
   One binary: C sim + C glyph paint + GL glyph-atlas draw.
   No Electron, no Node, no Python sidecar, no browser.
   Adaptive cadence: 60fps watched, 4fps hidden/paused-idle,
   backlog dropped (latest frame wins, SPSC spirit in one thread:
   sim producer -> triple-buffered grid -> GL consumer). */
#include "shell.h"
#include "glyph_atlas.h"
#include <stdio.h>
#include <time.h>
#include <sys/stat.h>
#ifdef __APPLE__
#include <OpenGL/gl.h>
#else
#include <GL/gl.h>
#endif

static double now_s(void){struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);
  return ts.tv_sec+ts.tv_nsec/1e9;}

/* ---------- persistence: settings + life/bank, plain text ---------- */
static void path_join(char*out,size_t cap,const char*dir,const char*name){
  snprintf(out,cap,"%s/%s",dir,name);}
static void save_spots(FILE*f,const char*kind,ReefSpot*s){
  for(int i=0;i<REEF_MAX_SPOTS;i++) if(s[i].used)
    fprintf(f,"spot %s %.4f %.4f %.4f %d %.3f\n",kind,
      s[i].pos[0],s[i].pos[1],s[i].pos[2],s[i].n,s[i].lt);}
void app_save(ReefApp*app,int force){
  double t=now_s(); if(!force && t-app->last_save<2.0) return;
  app->last_save=t;
  char p[600]; path_join(p,sizeof p,app->data_dir,"settings.txt");
  FILE*f=fopen(p,"w"); if(f){
    fprintf(f,"camera %s\nzoom %.4f\ncode %d\nbright %d\nminnows %d\n",
      app->camera,app->zoom,app->code,app->bright,app->sim.school.n);
    fclose(f);}
  path_join(p,sizeof p,app->data_dir,"reef-native-life.txt");
  f=fopen(p,"w"); if(!f) return;
  ReefLife*l=&app->sim.life;
  fprintf(f,"age %.3f\ncount %ld\nmemories %ld\nstats %d %d %d %d %d %d\n",
    l->base+app->sim.time,l->count,l->memories,l->hunt_n,l->hunt_paid,
    l->ignore_n,l->rest_n,l->pass_n,l->give_up_n);
  save_spots(f,"life_food",l->food); save_spots(f,"life_rests",l->rests);
  ReefBank*b=&app->sim.school.bank;
  save_spots(f,"bank_food",b->food); save_spots(f,"bank_plankton",b->plankton);
  save_spots(f,"bank_safe",b->safe); save_spots(f,"bank_threats",b->threats);
  fprintf(f,"school %ld %ld %ld\n",app->sim.school.devoured,
    app->sim.school.plankton_total,app->sim.school.plankton_by_fed);
  fclose(f); app->sim.dirty=0;
}
static ReefSpot* spot_list(ReefApp*app,const char*kind){
  if(!strcmp(kind,"life_food"))return app->sim.life.food;
  if(!strcmp(kind,"life_rests"))return app->sim.life.rests;
  if(!strcmp(kind,"bank_food"))return app->sim.school.bank.food;
  if(!strcmp(kind,"bank_plankton"))return app->sim.school.bank.plankton;
  if(!strcmp(kind,"bank_safe"))return app->sim.school.bank.safe;
  if(!strcmp(kind,"bank_threats"))return app->sim.school.bank.threats;
  return NULL;}
static void load_state(ReefApp*app){
  char p[600],line[512];
  path_join(p,sizeof p,app->data_dir,"settings.txt");
  FILE*f=fopen(p,"r");
  if(f){ while(fgets(line,sizeof line,f)){
      char s[64]; double d; int i;
      if(sscanf(line,"camera %63s",s)==1 &&
         (!strcmp(s,"clownfish")||!strcmp(s,"minnows")||!strcmp(s,"full")))
        strcpy(app->camera,s);
      else if(sscanf(line,"zoom %lf",&d)==1) app->zoom=reef_clamp(d,0.4,3.0);
      else if(sscanf(line,"code %d",&i)==1) app->code=!!i;
      else if(sscanf(line,"bright %d",&i)==1) app->bright=!!i;
      else if(sscanf(line,"minnows %d",&i)==1) app->minnows=(int)reef_clamp(i,0,30);
    } fclose(f);}
  path_join(p,sizeof p,app->data_dir,"reef-native-life.txt");
  f=fopen(p,"r"); if(!f) return;
  while(fgets(line,sizeof line,f)){
    double d,x,y,z,lt; long n; int cnt; char kind[64];
    if(sscanf(line,"age %lf",&d)==1) app->sim.life.base=d;
    else if(sscanf(line,"count %ld",&n)==1) app->sim.life.count=n;
    else if(sscanf(line,"memories %ld",&n)==1) app->sim.life.memories=n;
    else if(sscanf(line,"stats %d %d %d %d %d %d",&app->sim.life.hunt_n,
      &app->sim.life.hunt_paid,&app->sim.life.ignore_n,&app->sim.life.rest_n,
      &app->sim.life.pass_n,&app->sim.life.give_up_n)==6){}
    else if(sscanf(line,"school %ld %ld %ld",&app->sim.school.devoured,
      &app->sim.school.plankton_total,&app->sim.school.plankton_by_fed)==3){}
    else if(sscanf(line,"spot %63s %lf %lf %lf %d %lf",kind,&x,&y,&z,&cnt,&lt)==6){
      ReefSpot*s=spot_list(app,kind); if(!s) continue;
      for(int i=0;i<REEF_MAX_SPOTS;i++) if(!s[i].used){
        s[i].used=1;s[i].pos[0]=x;s[i].pos[1]=y;s[i].pos[2]=z;
        s[i].n=cnt;s[i].lt=lt;break;}}
  }
  fclose(f);
}

void app_init(ReefApp*app,const char*data_dir,uint32_t seed){
  memset(app,0,sizeof *app);
  strcpy(app->camera,"clownfish"); app->zoom=1.0; app->code=0;
  app->minnows=7; app->win_w=540; app->win_h=1006;
  snprintf(app->data_dir,sizeof app->data_dir,"%s",data_dir);
  mkdir(data_dir,0755);
  /* settings first for minnow count, then sim, then life/bank */
  char cam[16]; strcpy(cam,app->camera);
  load_state(app); (void)cam;
  int mn=app->minnows; char camera[16]; strcpy(camera,app->camera);
  double zoom=app->zoom; int code=app->code,bright=app->bright;
  reef_motes_init();
  reef_sim_init(&app->sim,seed,mn);
  strcpy(app->camera,camera); app->zoom=zoom; app->code=code; app->bright=bright;
  load_state(app); /* life/bank into the live sim */
  reef_view_init(&app->view);
}
void app_shutdown(ReefApp*app){ app_save(app,1); reef_view_free(&app->view);
  free(app->prev_chars); free(app->prev_ink); }

static void grid_for(ReefApp*app,int w,int h,int*cols,int*rows,int*wide){
  /* scene area approx: title 44 + controls 92 + status 22;
     code panel beside in wide, below in phone */
  int scene_h=h-158; if(scene_h<200)scene_h=200;
  int scene_w=w;
  if(app->code && w>h) scene_w=w*62/100;
  if((double)scene_w/scene_h>1.15){
    *cols=(int)reef_clamp(scene_w/REEF_CW,90,220);
    *rows=(int)reef_clamp(scene_h/REEF_CH,36,80); *wide=1;
  }else{ *cols=90; *rows=app->code?72:106; *wide=0; }
}
void app_frame(ReefApp*app,double now,int w,int h){
  static double last=0; if(!last)last=now;
  double dt=now-last; last=now;
  if(dt>0&&dt<1){ double f=1.0/dt; app->fps=app->fps?app->fps*0.92+f*0.08:f; }
  app->win_w=w; app->win_h=h;
  if(!app->paused && !app->hidden){
    app->accum+=dt<0.1?dt:0.1; int steps=0; double t0=now_s();
    while(app->accum>=REEF_STEP && steps<4){
      reef_sim_step(&app->sim,REEF_STEP); app->accum-=REEF_STEP; steps++;}
    if(steps==4)app->accum=0;
    if(steps)app->sim_ms=app->sim_ms*0.9+(now_s()-t0)*1000.0/steps*0.1;
    if(app->sim.dirty)app_save(app,0);
  }
  int cols,rows,wide; grid_for(app,w,h,&cols,&rows,&wide);
  reef_view_set_grid(&app->view,cols,rows,wide);
  double t0=now_s();
  reef_view_frame(&app->view,&app->sim,app->camera,app->zoom,app->code);
  app->grid_ms=app->grid_ms*0.9+(now_s()-t0)*1000.0*0.1;
  app->frames++;
  /* dirty cells vs previous grid (quantized ink) */
  int n=cols*rows;
  if(n>app->prev_cap){ free(app->prev_chars); free(app->prev_ink);
    app->prev_chars=malloc(n); app->prev_ink=malloc(n*3*sizeof(float));
    app->prev_cap=n; memset(app->prev_chars,255,n); }
  long dirty=0;
  for(int i=0;i<n;i++){
    if(app->prev_chars[i]!=app->view.chars[i]||
       fabsf(app->prev_ink[i*3]-app->view.ink[i*3])>0.03f||
       fabsf(app->prev_ink[i*3+1]-app->view.ink[i*3+1])>0.03f||
       fabsf(app->prev_ink[i*3+2]-app->view.ink[i*3+2])>0.03f)dirty++;
  }
  memcpy(app->prev_chars,app->view.chars,n);
  memcpy(app->prev_ink,app->view.ink,n*3*sizeof(float));
  app->dirty_cells=dirty;
}

/* ---------- GL draw: one dynamic vertex buffer, glyph atlas ---------- */
static GLuint atlas_tex=0;
static void atlas_init(void){
  if(atlas_tex)return;
  int W=2048,H=32; /* power-of-two for legacy GL; +solid column */
  unsigned char*buf=calloc(W*H,1);
  for(int g=0;g<ATLAS_N;g++)for(int y=0;y<ATLAS_CH;y++)
    memcpy(buf+y*W+g*ATLAS_CW,REEF_ATLAS[g]+y*ATLAS_CW,ATLAS_CW);
  for(int y=0;y<ATLAS_CH;y++)buf[y*W+ATLAS_N*ATLAS_CW]=255;
  glGenTextures(1,&atlas_tex); glBindTexture(GL_TEXTURE_2D,atlas_tex);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glTexImage2D(GL_TEXTURE_2D,0,GL_ALPHA,W,H,0,GL_ALPHA,GL_UNSIGNED_BYTE,buf);
  free(buf);
}
typedef struct{float x,y,u,v,r,g,b,a;} Vert;
static Vert*verts=NULL; static int verts_cap=0,verts_n=0;
static void vpush(float x,float y,float u,float v,float r,float g,float b,float a){
  if(verts_n>=verts_cap){verts_cap=verts_cap?verts_cap*2:65536;
    verts=realloc(verts,verts_cap*sizeof(Vert));}
  verts[verts_n++]=(Vert){x,y,u,v,r,g,b,a};}
static void quad(float x,float y,float w,float h,float r,float g,float b,float a){
  /* uv -1 = solid */
  vpush(x,y,-1,0,r,g,b,a); vpush(x+w,y,-1,0,r,g,b,a); vpush(x,y+h,-1,0,r,g,b,a);
  vpush(x+w,y,-1,0,r,g,b,a); vpush(x+w,y+h,-1,0,r,g,b,a); vpush(x,y+h,-1,0,r,g,b,a);}
static void glyph_quad(int glyph,float x,float y,float w,float h,
                       float r,float g,float b,float a){
  if(glyph<0||glyph>=ATLAS_N)return;
  float u0=glyph*ATLAS_CW/2048.0f,u1=(glyph+1)*ATLAS_CW/2048.0f;
  float vt=0.0f,vb=ATLAS_CH/32.0f;
  vpush(x,y,u0,vt,r,g,b,a); vpush(x+w,y,u1,vt,r,g,b,a); vpush(x,y+h,u0,vb,r,g,b,a);
  vpush(x+w,y,u1,vt,r,g,b,a); vpush(x+w,y+h,u1,vb,r,g,b,a); vpush(x,y+h,u0,vb,r,g,b,a);}
static void text_draw(const char*s,float x,float y,float scale,
                      float r,float g,float b,float a){
  float cw=ATLAS_CW*scale,ch=ATLAS_CH*scale;
  for(;*s;s++){ if(*s!=' ')glyph_quad(reef_glyph(*s),x,y,cw,ch,r,g,b,a); x+=cw; }}
static float text_w(const char*s,float scale){return strlen(s)*ATLAS_CW*scale;}

static const char*CODE_SECTIONS[4][12]={
 {"/* [swimmer] free entity, own memory */",
  "mode = cruise | to_anemone | rest | hunt",
  "sees morsel -> decide: hunt or ignore",
  "want = effort; hz = 0.70 + 1.05*e",
  "steer heading, thrust vs drag, spin",
  "choice + why recorded to life file",
  "favourite rest, food spots remembered",
  "hunt paid? outcome written back",
  "ignore_until: not every morsel",
  "rest in anemone, leave when hungry",
  "vision: 100deg eye, 7 cogs, nearest",
  "nothing forced: it chooses"},
 {"/* [body] procedural 3D clownfish */",
  "profile half-height/width by s",
  "orange, white stripes, dark borders",
  "thin-line fins, never ramp letters",
  "body bends: wave head to tail",
  "scatter points, per-cell winner",
  "depth darkens + softens glyphs",
  "eye, face, rim light from LIGHT",
  "tail root 0.53, pectoral beat",
  "project: camera lazy follow",
  "zoom multiplies camera base",
  "chars + ink grid, dirty cells only"},
 {"/* [pectorals] + minnow school */",
  "7 minnows, ONE collective bank",
  "cohesion alignment separation",
  "skittish: dart from clownfish",
  "piece: whole school pings nibble",
  "devour only when all have pinged",
  "missed it? graze plankton glow",
  "fed minnows leave plankton alone",
  "devour + plankton spots -> bank",
  "hide in coral, startle cooldown",
  "bank: food plankton safe threats",
  "school learns together, one unit"},
 {"/* [anemone] 50 arms x 14 nodes */",
  "chain nodes on a mound, springs",
  "current surge + fish wake drag",
  "no node inside the fish skin",
  "touch glow runs out to the tip",
  "plankton motes flash as he rushes",
  "wake sparks shed behind tail",
  "beat + curl per arm, seeded dice",
  "links keep length, root pinned",
  "glow decay, mote drift + fade",
  "rest pose from lon/lat/len dice",
  "native C, float32 arms, 60Hz"}};

void app_render(ReefApp*app,int w,int h){
  double t0=now_s();
  atlas_init();
  glViewport(0,0,w,h);
  glMatrixMode(GL_PROJECTION); glLoadIdentity();
  glOrtho(0,w,h,0,-1,1); glMatrixMode(GL_MODELVIEW); glLoadIdentity();
  glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
  int bright=app->bright;
  if(bright)glClearColor(0.16f,0.20f,0.26f,1); else glClearColor(0.008f,0.012f,0.02f,1);
  glClear(GL_COLOR_BUFFER_BIT);
  verts_n=0;
  float bg_r=bright?0.30f:0.03f,bg_g=bright?0.36f:0.05f,bg_b=bright?0.44f:0.07f;
  float fg_r=bright?0.95f:0.85f,fg_g=bright?0.97f:0.90f,fg_b=bright?1.0f:0.95f;
  /* window glass + sheen */
  quad(0,0,w,h,bg_r,bg_g,bg_b,0.97f);
  quad(0,0,w,h*0.38f,1,1,1,bright?0.10f:0.045f);
  /* titlebar */
  quad(0,43,w,1,1,1,1,0.10f);
  app->nbtn=0;
  struct{float x;float r,g,b;int id;} dots[3]={
    {16,0.88f,0.40f,0.35f,BTN_CLOSE},{40,0.89f,0.70f,0.25f,BTN_MIN},
    {64,0.34f,0.67f,0.35f,BTN_MAX}};
  for(int i=0;i<3;i++){ quad(dots[i].x,14,15,15,dots[i].r,dots[i].g,dots[i].b,1);
    app->btn[app->nbtn]=(typeof(app->btn[0])){dots[i].x,14,15,15,dots[i].id,"",0,0};
    app->nbtn++; }
  text_draw("The Reef Code",92,13,1.05f,fg_r,fg_g,fg_b,1);
  const char*badge="minnow build";
  float bw=text_w(badge,0.8f)+18;
  quad(w-bw-14,10,bw,24,0.08f,0.20f,0.14f,0.8f);
  text_draw(badge,w-bw-5,14,0.8f,0.62f,0.85f,0.73f,1);
  /* layout */
  int wide=w>h;
  float controls_h=(w>h?64:104),status_h=24;
  float scene_x=8,scene_y=50,scene_w=w-16,scene_h=h-50-controls_h-status_h-8;
  float code_x=8,code_y=0,code_w=w-16,code_h=0;
  if(app->code&&wide){ scene_w=w*0.62f-12; code_x=scene_w+16;
    code_w=w-code_x-8; code_y=50; code_h=scene_h; }
  else if(app->code){ code_h=scene_h*0.30f; scene_h-=code_h+6;
    code_y=scene_y+scene_h+6; }
  /* scene water */
  quad(scene_x,scene_y,scene_w,scene_h,bright?0.20f:0.016f,
       bright?0.28f:0.04f,bright?0.36f:0.06f,0.9f);
  /* glyph grid fit */
  ReefView*v=&app->view;
  float fit=fminf(scene_w/(v->cols*REEF_CW),scene_h/(v->rows*REEF_CH));
  float dw=v->cols*REEF_CW*fit,dh=v->rows*REEF_CH*fit;
  float dx=scene_x+(scene_w-dw)/2,dy=scene_y+(scene_h-dh)/2;
  float cw=REEF_CW*fit,ch=REEF_CH*fit;
  float gs=fminf(1.0f,(float)v->zoom_eff*fmaxf(0.45f,fit));
  /* glow pass: enlarged faint glyphs, scale-aware (crisp zoomed out) */
  float glow_a=(bright?0.10f:0.16f)*gs;
  if(glow_a>0.01f){
    float pad=cw*0.55f;
    for(int r=0;r<v->rows;r++)for(int c=0;c<v->cols;c++){
      int i=r*v->cols+c; int g=v->chars[i]; if(!g)continue;
      float ir=v->ink[i*3],ig=v->ink[i*3+1],ib=v->ink[i*3+2];
      if(ir+ig+ib<0.55f)continue;
      glyph_quad(g,dx+c*cw-pad,dy+r*ch-pad,cw+2*pad,ch+2*pad,ir,ig,ib,glow_a);
    }
  }
  /* crisp pass */
  for(int r=0;r<v->rows;r++)for(int c=0;c<v->cols;c++){
    int i=r*v->cols+c; int g=v->chars[i]; if(!g)continue;
    glyph_quad(g,dx+c*cw,dy+r*ch,cw,ch,
      v->ink[i*3],v->ink[i*3+1],v->ink[i*3+2],1.0f);
  }
  /* note + handle */
  char note[160];
  snprintf(note,sizeof note,"tail %.1f Hz   speed %.2f   chars %d",
    app->sim.fish.hz,reef_clownfish_speed(&app->sim.fish),v->chars_count);
  text_draw(note,scene_x+10,scene_y+scene_h-22,0.78f,0.47f,0.52f,0.59f,1);
  text_draw("@ascii.lab",scene_x+scene_w-text_w("@ascii.lab",0.78f)-10,
    scene_y+scene_h-22,0.78f,0.47f,0.52f,0.59f,1);
  /* code panel */
  if(app->code){
    quad(code_x,code_y,code_w,code_h,bright?0.24f:0.02f,
         bright?0.30f:0.035f,bright?0.38f:0.05f,0.92f);
    int sec=reef_sim_section(&app->sim);
    float scale=code_w>520?0.82f:0.68f;
    int lines=(int)((code_h-16)/(ATLAS_CH*scale));
    if(lines>12)lines=12;
    for(int i=0;i<lines;i++){
      char ln[8]; snprintf(ln,sizeof ln,"%3d",i+1);
      text_draw(ln,code_x+8,code_y+8+i*ATLAS_CH*scale,scale,0.4f,0.45f,0.5f,1);
      const char*s=CODE_SECTIONS[sec][i];
      int comment=s[0]=='/';
      text_draw(s,code_x+8+4*ATLAS_CW*scale,code_y+8+i*ATLAS_CH*scale,scale,
        comment?0.55f:0.82f,comment?0.75f:0.88f,comment?0.65f:0.92f,1);
    }
  }
  /* controls */
  float cy=h-status_h-controls_h+8;
  typedef struct{const char*label;int id;int active;int disabled;} BtnDef;
  char zoom_label[16],count_label[24];
  snprintf(zoom_label,sizeof zoom_label,"%d%%",(int)lround(app->zoom*100));
  snprintf(count_label,sizeof count_label,"%d minnows",app->sim.school.n);
  BtnDef defs[]={
    {"clownfish",BTN_CAM0,!strcmp(app->camera,"clownfish"),0},
    {"minnows",BTN_CAM1,!strcmp(app->camera,"minnows"),0},
    {"full",BTN_CAM2,!strcmp(app->camera,"full"),0},
    {"-",BTN_ZOUT,0,app->zoom<=0.401},
    {zoom_label,BTN_ZRESET,app->zoom!=1.0,0},
    {"+",BTN_ZIN,0,app->zoom>=2.99},
    {"code",BTN_CODE,app->code,0},
    {app->paused?"resume":"pause",BTN_PAUSE,app->paused,0},
    {"-",BTN_MMINUS,0,app->sim.school.n<=0},
    {count_label,0,0,1},
    {"+",BTN_MPLUS,0,app->sim.school.n>=30},
    {bright?"bright":"black",BTN_THEME,bright,0},
    {"jellyfish . coming",BTN_JELLY,0,1},
  };
  float bx=8,by=cy; float scale=0.82f;
  for(unsigned i=0;i<sizeof(defs)/sizeof(defs[0]);i++){
    float bw2=text_w(defs[i].label,scale)+20;
    if(bx+bw2>w-8){bx=8;by+=34;}
    float a=defs[i].disabled?0.35f:1.0f;
    if(defs[i].active)quad(bx,by,bw2,28,0.55f,0.85f,0.68f,0.9f*a);
    else quad(bx,by,bw2,28,bright?0.34f:0.07f,bright?0.40f:0.09f,
              bright?0.48f:0.12f,0.85f*a);
    float tr=defs[i].active?0.05f:fg_r,tg=defs[i].active?0.12f:fg_g,
          tb=defs[i].active?0.08f:fg_b;
    text_draw(defs[i].label,bx+10,by+6,scale,tr,tg,tb,a);
    if(defs[i].id&&app->nbtn<20){
      app->btn[app->nbtn]=(typeof(app->btn[0])){bx,by,bw2,28,defs[i].id,"",
        defs[i].active,defs[i].disabled};
      app->nbtn++;}
    bx+=bw2+7;
  }
  /* status */
  int bank_counts[4]; reef_bank_counts(&app->sim.school.bank,bank_counts);
  char status[256];
  snprintf(status,sizeof status,
    "%s . minnows %s . devoured %ld . plankton %ld . %d fps%s",
    reef_mode_name(app->sim.fish.mode),
    reef_school_mode_name(app->sim.school.mode),
    app->sim.school.devoured,app->sim.school.plankton_total,
    (int)lround(app->fps),
    app->paused?" . paused":"");
  text_draw(status,10,h-status_h+5,0.66f,0.55f,0.62f,0.68f,1);
  /* flush one buffer, two texture states */
  glEnable(GL_TEXTURE_2D); glBindTexture(GL_TEXTURE_2D,atlas_tex);
  glEnableClientState(GL_VERTEX_ARRAY);
  glEnableClientState(GL_TEXTURE_COORD_ARRAY);
  glEnableClientState(GL_COLOR_ARRAY);
  glVertexPointer(2,GL_FLOAT,sizeof(Vert),&verts[0].x);
  glTexCoordPointer(2,GL_FLOAT,sizeof(Vert),&verts[0].u);
  glColorPointer(4,GL_FLOAT,sizeof(Vert),&verts[0].r);
  /* solid quads have u=-1: clamp samples atlas edge alpha~0, so draw
     solids with texturing off first via two passes over ranges is
     complex; instead alpha-test style: solids stored first? They are
     interleaved. Use fragment trick: texture alpha multiplies color;
     solid uv(-1,0) wraps to glyph0 space alpha 0 -> invisible. So we
     must split: pass1 texture off draws all (glyphs become blocks),
     pass2 texture on. Instead rebuild order: draw with GL_MODULATE
     and give solids uv of a fully opaque texel: handled below by
     patching u=-1 to atlas solid point before flush. */
  for(int i=0;i<verts_n;i++) if(verts[i].u<0){verts[i].u=(ATLAS_N*ATLAS_CW+0.5f)/2048.0f;verts[i].v=0.28f;}
  glDrawArrays(GL_TRIANGLES,0,verts_n);
  glDisableClientState(GL_VERTEX_ARRAY);
  glDisableClientState(GL_TEXTURE_COORD_ARRAY);
  glDisableClientState(GL_COLOR_ARRAY);
  glDisable(GL_TEXTURE_2D);
  app->paint_ms=app->paint_ms*0.9+(now_s()-t0)*1000.0*0.1;
}

static void set_camera(ReefApp*app,const char*c){
  strcpy(app->camera,c); app_save(app,1);}
void app_click(ReefApp*app,float x,float y){
  for(int i=0;i<app->nbtn;i++){
    typeof(app->btn[0])*b=&app->btn[i];
    if(b->disabled)continue;
    if(x>=b->x&&x<b->x+b->w&&y>=b->y&&y<b->y+b->h){
      switch(b->id){
        case BTN_CLOSE: app->quit=1; break;
        case BTN_MIN: app->hidden=1; break;
        case BTN_MAX: app->fullscreen=!app->fullscreen; break;
        case BTN_CAM0: set_camera(app,"clownfish"); break;
        case BTN_CAM1: set_camera(app,"minnows"); break;
        case BTN_CAM2: set_camera(app,"full"); break;
        case BTN_ZOUT: app->zoom=reef_clamp(app->zoom/1.25,0.4,3.0); app_save(app,1); break;
        case BTN_ZIN: app->zoom=reef_clamp(app->zoom*1.25,0.4,3.0); app_save(app,1); break;
        case BTN_ZRESET: app->zoom=1.0; app_save(app,1); break;
        case BTN_CODE: app->code=!app->code; app_save(app,1); break;
        case BTN_PAUSE: app->paused=!app->paused; break;
        case BTN_MMINUS: reef_school_remove(&app->sim.school,1); app_save(app,1); break;
        case BTN_MPLUS: reef_school_add(&app->sim.school,1); app_save(app,1); break;
        case BTN_THEME: app->bright=!app->bright; app_save(app,1); break;
      }
      return;
    }
  }
}
void app_key(ReefApp*app,int key){
  if(key>='A'&&key<='Z')key+=32;
  switch(key){
    case '1': set_camera(app,"clownfish"); break;
    case '2': set_camera(app,"minnows"); break;
    case '3': set_camera(app,"full"); break;
    case '+': case '=': app->zoom=reef_clamp(app->zoom*1.25,0.4,3.0); app_save(app,1); break;
    case '-': app->zoom=reef_clamp(app->zoom/1.25,0.4,3.0); app_save(app,1); break;
    case '0': app->zoom=1.0; app_save(app,1); break;
    case ' ': app->paused=!app->paused; break;
    case 'c': app->code=!app->code; app_save(app,1); break;
    case 't': app->bright=!app->bright; app_save(app,1); break;
    case 'f': app->fullscreen=!app->fullscreen; break;
    case 27: if(app->fullscreen)app->fullscreen=0; else app->quit=1; break;
    case 'q': app->quit=1; break;
  }
}

/* ---------- headless bench + screenshot (identity / load proof) ---------- */
int app_bench(int seconds,uint32_t seed,const char*shot_path){
  ReefApp app; char dir[]="/tmp/reef-native-bench";
  app_init(&app,dir,seed);
  strcpy(app.camera,"clownfish"); app.zoom=1.0; app.code=0; app.bright=0;
  int frames=seconds*60;
  double t0=now_s(); long chars=0;
  for(int i=0;i<frames;i++){
    reef_sim_step(&app.sim,REEF_STEP);
    reef_view_set_grid(&app.view,90,72,0);
    reef_view_frame(&app.view,&app.sim,app.camera,app.zoom,1);
    chars+=app.view.chars_count;
  }
  double el=now_s()-t0;
  int bc[4]; reef_bank_counts(&app.sim.school.bank,bc);
  double rms,mx; reef_school_spread(&app.sim.school,&rms,&mx);
  printf("bench seconds=%d frames=%d elapsed=%.3fs fps=%.1f ms/frame=%.3f\n",
    seconds,frames,el,frames/el,el*1000.0/frames);
  printf("state time=%.1f clownfish=%s memories=%ld minnows=%d school=%s "
    "pings=%d/%d devoured=%ld plankton=%ld plankton_by_fed=%ld bank=%d/%d/%d/%d "
    "spread=%.3f/%.3f chars_avg=%ld\n",
    app.sim.time,reef_mode_name(app.sim.fish.mode),app.sim.life.count,
    app.sim.school.n,reef_school_mode_name(app.sim.school.mode),
    app.sim.school.ping_count,app.sim.school.n,app.sim.school.devoured,
    app.sim.school.plankton_total,app.sim.school.plankton_by_fed,
    bc[0],bc[1],bc[2],bc[3],rms,mx,chars/frames);
  if(shot_path){
    int W=90*ATLAS_CW,H=72*ATLAS_CH;
    unsigned char*img=calloc(W*H*3,1);
    for(int i=0;i<W*H;i++){img[i*3]=3;img[i*3+1]=6;img[i*3+2]=10;}
    ReefView*v=&app.view;
    for(int r=0;r<v->rows;r++)for(int c=0;c<v->cols;c++){
      int i=r*v->cols+c,g=v->chars[i]; if(!g||g>=ATLAS_N)continue;
      for(int y=0;y<ATLAS_CH;y++)for(int x=0;x<ATLAS_CW;x++){
        float a=REEF_ATLAS[g][y*ATLAS_CW+x]/255.0f; if(a<=0)continue;
        int o=((r*ATLAS_CH+y)*W+(c*ATLAS_CW+x))*3;
        img[o]=(unsigned char)(img[o]*(1-a)+v->ink[i*3]*255*a);
        img[o+1]=(unsigned char)(img[o+1]*(1-a)+v->ink[i*3+1]*255*a);
        img[o+2]=(unsigned char)(img[o+2]*(1-a)+v->ink[i*3+2]*255*a);
      }}
    FILE*f=fopen(shot_path,"wb");
    if(f){fprintf(f,"P6\n%d %d\n255\n",W,H);fwrite(img,1,W*H*3,f);fclose(f);
      printf("screenshot %s %dx%d\n",shot_path,W,H);}
    free(img);
  }
  app_shutdown(&app);
  return 0;
}
