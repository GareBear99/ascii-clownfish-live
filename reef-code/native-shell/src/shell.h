#ifndef REEF_SHELL_H
#define REEF_SHELL_H
#include "reef_core.h"
typedef struct{
  ReefSim sim; ReefView view;
  char camera[16]; double zoom; int code,paused,bright,minnows;
  int fullscreen,hidden,quit;
  char data_dir[512];
  double fps,sim_ms,grid_ms,paint_ms,accum,last_save;
  long frames,dirty_cells;
  uint8_t *prev_chars; float *prev_ink; int prev_cap;
  int win_w,win_h;
  /* button rects filled by layout: x,y,w,h,id */
  struct{float x,y,w,h; int id; char label[32]; int active,disabled;} btn[20];
  int nbtn;
} ReefApp;
enum{BTN_CLOSE=1,BTN_MIN,BTN_MAX,BTN_CAM0,BTN_CAM1,BTN_CAM2,BTN_ZOUT,BTN_ZRESET,BTN_ZIN,BTN_CODE,BTN_PAUSE,BTN_MMINUS,BTN_MPLUS,BTN_THEME,BTN_JELLY};
void app_init(ReefApp*app,const char*data_dir,uint32_t seed);
void app_frame(ReefApp*app,double now,int w,int h); /* sim+grid, adaptive */
void app_render(ReefApp*app,int w,int h);           /* GL one-pass */
void app_key(ReefApp*app,int key);                  /* ascii, 27 esc */
void app_click(ReefApp*app,float x,float y);
void app_save(ReefApp*app,int force);
void app_shutdown(ReefApp*app);
int app_bench(int seconds,uint32_t seed,const char*shot_path);
#endif
