/* Linux X11/GLX platform for The Reef Code native shell. */
#include "shell.h"
#include <X11/Xlib.h>
#include <X11/keysym.h>
#include <GL/glx.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
static double now_s(void){struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);
  return ts.tv_sec+ts.tv_nsec/1e9;}
int main(int argc,char**argv){
  const char*data_dir="reef-native-data"; uint32_t seed=7;
  for(int i=1;i<argc;i++){
    if(!strcmp(argv[i],"--bench")&&i+1<argc){
      int secs=atoi(argv[++i]);
      const char*shot=(i+1<argc&&argv[i+1][0]!='-')?argv[++i]:NULL;
      return app_bench(secs,seed,shot);}
    if(!strcmp(argv[i],"--data-dir")&&i+1<argc)data_dir=argv[++i];
    if(!strcmp(argv[i],"--seed")&&i+1<argc)seed=(uint32_t)atol(argv[++i]);
  }
  Display*dpy=XOpenDisplay(NULL);
  if(!dpy){fprintf(stderr,"no X display; use --bench\n");return 1;}
  int att[]={GLX_RGBA,GLX_DOUBLEBUFFER,GLX_DEPTH_SIZE,0,None};
  XVisualInfo*vi=glXChooseVisual(dpy,DefaultScreen(dpy),att);
  Colormap cmap=XCreateColormap(dpy,RootWindow(dpy,vi->screen),vi->visual,AllocNone);
  XSetWindowAttributes swa={0}; swa.colormap=cmap;
  swa.event_mask=ExposureMask|KeyPressMask|ButtonPressMask|StructureNotifyMask|VisibilityChangeMask;
  Window win=XCreateWindow(dpy,RootWindow(dpy,vi->screen),0,0,540,1006,0,
    vi->depth,InputOutput,vi->visual,CWColormap|CWEventMask,&swa);
  XStoreName(dpy,win,"The Reef Code");
  XClassHint hint={"TheReefCode","The Reef Code"}; XSetClassHint(dpy,win,&hint);
  Atom wm_delete=XInternAtom(dpy,"WM_DELETE_WINDOW",False);
  XSetWMProtocols(dpy,win,&wm_delete,1);
  GLXContext ctx=glXCreateContext(dpy,vi,NULL,GL_TRUE);
  glXMakeCurrent(dpy,win,ctx);
  XMapWindow(dpy,win);
  ReefApp app; app_init(&app,data_dir,seed);
  int w=540,h=1006,was_fs=0;
  Atom net_wm_state=XInternAtom(dpy,"_NET_WM_STATE",False);
  Atom net_fs=XInternAtom(dpy,"_NET_WM_STATE_FULLSCREEN",False);
  while(!app.quit){
    while(XPending(dpy)){
      XEvent ev; XNextEvent(dpy,&ev);
      if(ev.type==ConfigureNotify){w=ev.xconfigure.width;h=ev.xconfigure.height;}
      else if(ev.type==VisibilityNotify)
        app.hidden=(ev.xvisibility.state==VisibilityFullyObscured);
      else if(ev.type==ButtonPress)
        app_click(&app,ev.xbutton.x,ev.xbutton.y);
      else if(ev.type==KeyPress){
        KeySym ks=XLookupKeysym(&ev.xkey,0);
        if(ks==XK_Escape)app_key(&app,27);
        else if(ks<128)app_key(&app,(int)ks);
      }else if(ev.type==ClientMessage&&
               (Atom)ev.xclient.data.l[0]==wm_delete)app.quit=1;
    }
    if(app.fullscreen!=was_fs){
      was_fs=app.fullscreen;
      XEvent ev={0}; ev.type=ClientMessage; ev.xclient.window=win;
      ev.xclient.message_type=net_wm_state; ev.xclient.format=32;
      ev.xclient.data.l[0]=app.fullscreen?1:0;
      ev.xclient.data.l[1]=net_fs;
      XSendEvent(dpy,RootWindow(dpy,vi->screen),False,
        SubstructureRedirectMask|SubstructureNotifyMask,&ev);
    }
    double frame_start=now_s();
    app_frame(&app,frame_start,w,h);
    app_render(&app,w,h);
    glXSwapBuffers(dpy,win);
    /* adaptive cadence: 60 watched, 4 hidden/paused-idle */
    double target=(app.hidden||app.paused)?0.25:1.0/60.0;
    double elapsed=now_s()-frame_start;
    if(elapsed<target)usleep((useconds_t)((target-elapsed)*1e6));
  }
  app_shutdown(&app);
  glXMakeCurrent(dpy,None,NULL); glXDestroyContext(dpy,ctx);
  XDestroyWindow(dpy,win); XCloseDisplay(dpy);
  return 0;
}
