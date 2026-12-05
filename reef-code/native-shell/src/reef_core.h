/* The Reef Code — native core. One binary, no Electron, no Node,
   no Python sidecar. Sim + glyph paint in C, ported from the
   verified web port (docs/reef.js) which mirrors the Python engine:
   clownfish (own memory) + minnow school (ONE collective bank) +
   anemone + lazy camera + morsel. later arrivals are the later
   update and are NOT in this build; jellyfish is coming. */
#ifndef REEF_CORE_H
#define REEF_CORE_H
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>

#define REEF_TAU 6.283185307179586
#define REEF_CW 12.0
#define REEF_CH 18.0
#define REEF_CAM_D 7.0
#define REEF_STEP (1.0/60.0)
#define REEF_FLOOR (-1.42)
#define REEF_MAX_MINNOWS 30
#define REEF_MOTES 470
#define REEF_WAKE 460
#define REEF_ARMS 50
#define REEF_NODES 14
#define REEF_MAX_SPOTS 96

static inline double reef_clamp(double x,double a,double b){return x<a?a:(x>b?b:x);}
static inline double reef_ease(double x){x=reef_clamp(x,0,1);return (3-2*x)*x*x;}
static inline double reef_dist3(const double*a,const double*b){
  double x=a[0]-b[0],y=a[1]-b[1],z=a[2]-b[2];return sqrt(x*x+y*y+z*z);}
static inline double reef_angwrap(double x){
  double r=fmod(x+M_PI,REEF_TAU); if(r<0)r+=REEF_TAU; return r-M_PI;}
static inline int reef_glyph(char c){return (unsigned char)c-32;}

/* mulberry32, identical dice to the JS/Python ports */
typedef struct{uint32_t s; int has_spare; double spare;} ReefRng;
static inline uint32_t reef_rng_u32(ReefRng*r){
  r->s+=0x6D2B79F5u; uint32_t z=r->s;
  z=(z^(z>>15))*(z|1u); z^=z+((z^(z>>7))*(z|61u));
  return z^(z>>14);}
static inline double reef_rng_next(ReefRng*r){return reef_rng_u32(r)/4294967296.0;}
static inline double reef_rng_uniform(ReefRng*r,double a,double b){return a+(b-a)*reef_rng_next(r);}
static inline int reef_rng_int(ReefRng*r,int n){return (int)(reef_rng_next(r)*n);}
double reef_rng_normal(ReefRng*r); /* Box-Muller with spare, JS order */

typedef struct{double pos[3]; int n; double lt; int used;} ReefSpot;
typedef struct{
  double base; long count; long memories;
  ReefSpot food[REEF_MAX_SPOTS], rests[REEF_MAX_SPOTS];
  int hunt_n,hunt_paid,ignore_n,rest_n,pass_n,give_up_n;
} ReefLife;
typedef struct{
  ReefSpot food[REEF_MAX_SPOTS],plankton[REEF_MAX_SPOTS],
           safe[REEF_MAX_SPOTS],threats[REEF_MAX_SPOTS];
} ReefBank;

enum{REEF_MODE_CRUISE=0,REEF_MODE_TO_ANEMONE,REEF_MODE_REST,REEF_MODE_HUNT};
typedef struct ReefSim ReefSim;
typedef struct{
  ReefRng *rng; ReefLife *life;
  double p[3],prev_p[3],a,th,v,e,phi,hz,spin,slowing;
  int mode; double mode_t,want,cruise_a,cruise_th,stare_t,rest_t;
  char choice[64],choice_why[128];
  double ignore_until,last_rest_end,last_rest_start;
} ReefClownfish;

typedef struct{
  ReefRng rng; int idx; double p[3],a,th,v;
  double burst_t,dart_t,fed_until; int mote_idx; double mote_t;
} ReefMinnow;
enum{REEF_SCHOOL_SCHOOL=0,REEF_SCHOOL_FOOD,REEF_SCHOOL_HIDE,REEF_SCHOOL_DART};
typedef struct{
  ReefRng *rng; ReefBank bank; ReefMinnow fish[REEF_MAX_MINNOWS]; int n;
  int mode; double decide_t,hide_t,startle_cooldown;
  double hide_spot[3]; int has_hide;
  double food_target[3]; int has_food; long piece_id;
  int pings[REEF_MAX_MINNOWS]; int ping_count;
  long devoured,plankton_total,plankton_by_fed,startles;
  int next_idx; double centre_cache[3];
} ReefSchool;

typedef struct{
  double centre[3];
  float rest[REEF_ARMS*REEF_NODES*3],x[REEF_ARMS*REEF_NODES*3],
        v[REEF_ARMS*REEF_NODES*3];
  float offset[REEF_ARMS*(REEF_NODES-1)*3],link[REEF_ARMS*(REEF_NODES-1)];
  double side[REEF_ARMS][3],fore[REEF_ARMS][3]; float back[REEF_ARMS];
  int beat[REEF_ARMS][2]; double phase[REEF_ARMS][2];
  float stiff[REEF_NODES-1],drag[REEF_NODES];
  float glow[REEF_ARMS*REEF_NODES];
  float lit[REEF_MOTES],off[REEF_MOTES*3];
  float wake[REEF_WAKE*3],born[REEF_WAKE];
  double owed,now; ReefRng dice;
} ReefAnemone;

typedef struct{double x,y,z,lead,zoom;} ReefCamera;

struct ReefSim{
  ReefRng rng; double time;
  ReefLife life; ReefClownfish fish; ReefAnemone anemone;
  ReefCamera camera; ReefSchool school;
  int has_morsel; long morsel_id,morsel_seq;
  double morsel_pos[3],morsel_from[3],morsel_age,next_morsel_at;
  int has_eaten; double eaten_pos[3],eaten_t;
  int choices_sightings,choices_hunt,choices_ignore,choices_rest,
      choices_pass,choices_give_up,choices_hunt_paid,choices_wander,
      choices_food_spot,choices_anemone,choices_leave_rest;
  double last_dart; int dart_events;
  int dirty; /* persistence dirty flag */
};

/* life / bank (reef_life.c) */
void reef_life_init(ReefLife*l);
double reef_life_age_now(ReefLife*l,double t);
void reef_life_record(ReefSim*sim,const char*event,const double*pos,int paid /*-1 none*/);
int reef_life_favorite_rest(ReefLife*l,double out[3]);
int reef_life_food_spot(ReefLife*l,double out[3]);
double reef_life_hunt_success(ReefLife*l);
void reef_bank_init(ReefBank*b);
void reef_bank_note(ReefBank*b,const char*kind,const double*pos,double t);
void reef_bank_counts(ReefBank*b,int out[4]);
int reef_bank_favorite_food(ReefBank*b,double out[3]);
int reef_bank_favorite_safe(ReefBank*b,double out[3]);
void reef_spot_note(ReefSpot*spots,const double*pos,double t);
int reef_spot_best(ReefSpot*spots,double out[3]);

/* clownfish (reef_clownfish.c) */
void reef_clownfish_init(ReefClownfish*f,ReefRng*rng,ReefLife*life);
void reef_clownfish_step(ReefClownfish*f,double dt,ReefSim*sim);
void reef_clownfish_pose(ReefClownfish*f,double place[3],double*yaw,double*pitch);
double reef_clownfish_speed(ReefClownfish*f);
const char* reef_mode_name(int mode);

/* school (reef_school.c) */
void reef_school_init(ReefSchool*s,ReefRng*rng,int n);
void reef_school_step(ReefSchool*s,double dt,ReefSim*sim);
void reef_school_add(ReefSchool*s,int n);
void reef_school_remove(ReefSchool*s,int n);
void reef_school_centre(ReefSchool*s,double out[3]);
void reef_school_spread(ReefSchool*s,double*rms,double*mx);
const char* reef_school_mode_name(int mode);

/* anemone + sim (reef_sim.c) */
void reef_anemone_init(ReefAnemone*a,const double centre[3]);
void reef_anemone_step(ReefAnemone*a,const double place[3],double yaw,double roll,const double earlier[3],double t);
void reef_sim_init(ReefSim*sim,uint32_t seed,int minnows);
void reef_sim_step(ReefSim*sim,double dt);
void reef_sim_spawn_morsel(ReefSim*sim);
int reef_sim_section(ReefSim*sim);
void reef_sim_vision(ReefSim*sim,char*sees,int sees_cap,double*dist,char cogs[8]);
extern const double REEF_LAYOUT_WEED[3];
extern double REEF_MOTES_POS[REEF_MOTES][3]; /* filled by reef_motes_init() */
void reef_motes_init(void);

/* view / glyph paint (reef_view.c) */
typedef struct{
  int cols,rows,wide;
  uint8_t *chars,*owner; float *ink,*zbuf,*dmap; int cap;
  int chars_count; double zoom_eff;
} ReefView;
void reef_view_init(ReefView*v);
void reef_view_set_grid(ReefView*v,int cols,int rows,int wide);
void reef_view_frame(ReefView*v,ReefSim*sim,const char*camera,double user_zoom,int code_on);
void reef_view_free(ReefView*v);
#endif
