CC ?= cc
CFLAGS ?= -O3 -march=native -ffp-contract=off -Wall -Wextra -Wno-unused-parameter
SRC = src/reef_clownfish.c src/reef_life.c src/reef_school.c src/reef_sim.c src/reef_view.c src/shell.c
UNAME := $(shell uname -s)
ifeq ($(UNAME),Darwin)
  BIN = TheReefCode
  PLATFORM = src/main_mac.m
  LIBS = -framework Cocoa -framework OpenGL -lm
else
  BIN = the-reef-code
  PLATFORM = src/main_linux.c
  LIBS = -lX11 -lGL -lm
endif
all: $(BIN)
$(BIN): $(SRC) $(PLATFORM) src/reef_core.h src/shell.h src/glyph_atlas.h
	$(CC) $(CFLAGS) -o $@ $(SRC) $(PLATFORM) $(LIBS)
bench: $(BIN)
	./$(BIN) --bench 60 preview/native-bench.ppm
clean:
	rm -f the-reef-code TheReefCode
.PHONY: all bench clean
