/* macOS Cocoa/OpenGL platform for The Reef Code native shell.
   Intel x64 first (Gary's mini); same source builds arm64.
   Native traffic lights: green = fullscreen fill, phone-sized
   windowed. No Electron, no Node, no Python. */
#import <Cocoa/Cocoa.h>
#import <OpenGL/gl.h>
#include "shell.h"
#include <time.h>

static ReefApp app;
static double now_s(void){struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);
  return ts.tv_sec+ts.tv_nsec/1e9;}

@interface ReefViewGL : NSOpenGLView
@end
@implementation ReefViewGL
- (BOOL)acceptsFirstResponder { return YES; }
- (void)drawRect:(NSRect)dirty {
  NSRect b=[self bounds];
  int w=(int)b.size.width, h=(int)b.size.height;
  app_frame(&app,now_s(),w,h);
  app_render(&app,w,h);
  [[self openGLContext] flushBuffer];
}
- (void)mouseDown:(NSEvent*)ev {
  NSPoint p=[self convertPoint:[ev locationInWindow] fromView:nil];
  app_click(&app,(float)p.x,(float)([self bounds].size.height-p.y));
  if(app.fullscreen && !([[self window] styleMask] & NSWindowStyleMaskFullScreen))
    [[self window] toggleFullScreen:nil];
  else if(!app.fullscreen && ([[self window] styleMask] & NSWindowStyleMaskFullScreen))
    [[self window] toggleFullScreen:nil];
  [self setNeedsDisplay:YES];
}
- (void)keyDown:(NSEvent*)ev {
  NSString*s=[ev charactersIgnoringModifiers];
  if([s length]){
    unichar c=[s characterAtIndex:0];
    if(c==27)app_key(&app,27); else if(c<128)app_key(&app,(int)c);
    if(app.fullscreen && !([[self window] styleMask] & NSWindowStyleMaskFullScreen))
      [[self window] toggleFullScreen:nil];
    else if(!app.fullscreen && ([[self window] styleMask] & NSWindowStyleMaskFullScreen))
      [[self window] toggleFullScreen:nil];
  }
  [self setNeedsDisplay:YES];
}
@end

@interface ReefDelegate : NSObject <NSApplicationDelegate>
@property (nonatomic,strong) NSWindow*window;
@property (nonatomic,strong) NSTimer*timer;
@end
@implementation ReefDelegate
- (void)applicationDidFinishLaunching:(NSNotification*)n {
  NSRect frame=NSMakeRect(0,0,540,1006);
  NSWindowStyleMask style=NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|
    NSWindowStyleMaskMiniaturizable|NSWindowStyleMaskResizable;
  self.window=[[NSWindow alloc] initWithContentRect:frame styleMask:style
    backing:NSBackingStoreBuffered defer:NO];
  [self.window setTitle:@"The Reef Code"];
  [self.window setCollectionBehavior:NSWindowCollectionBehaviorFullScreenPrimary];
  NSOpenGLPixelFormatAttribute attrs[]={
    NSOpenGLPFAOpenGLProfile,NSOpenGLProfileVersionLegacy,
    NSOpenGLPFADoubleBuffer,NSOpenGLPFAAccelerated,0};
  NSOpenGLPixelFormat*fmt=[[NSOpenGLPixelFormat alloc] initWithAttributes:attrs];
  ReefViewGL*view=[[ReefViewGL alloc] initWithFrame:frame pixelFormat:fmt];
  [self.window setContentView:view];
  [self.window center];
  [self.window makeKeyAndOrderFront:nil];
  [self.window makeFirstResponder:view];
  /* adaptive cadence timer: rescheduled by app state each tick */
  self.timer=[NSTimer scheduledTimerWithTimeInterval:1.0/60.0
    target:self selector:@selector(tick:) userInfo:nil repeats:YES];
}
- (void)tick:(NSTimer*)t {
  app.hidden=![self.window isVisible]||[self.window isMiniaturized]||
             !([NSApp isActive]);
  if(app.quit){[NSApp terminate:nil];return;}
  [[self.window contentView] setNeedsDisplay:YES];
  double target=(app.hidden||app.paused)?0.25:1.0/60.0;
  if(fabs([self.timer timeInterval]-target)>0.001){
    [self.timer invalidate];
    self.timer=[NSTimer scheduledTimerWithTimeInterval:target
      target:self selector:@selector(tick:) userInfo:nil repeats:YES];
  }
}
- (void)applicationWillTerminate:(NSNotification*)n { app_shutdown(&app); }
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication*)a { return YES; }
@end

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
  app_init(&app,data_dir,seed);
  @autoreleasepool{
    NSApplication*nsapp=[NSApplication sharedApplication];
    ReefDelegate*del=[[ReefDelegate alloc] init];
    [nsapp setDelegate:del];
    [nsapp setActivationPolicy:NSApplicationActivationPolicyRegular];
    [nsapp activateIgnoringOtherApps:YES];
    [nsapp run];
  }
  return 0;
}
