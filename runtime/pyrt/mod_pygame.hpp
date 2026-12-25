// Python's pygame, a part of it, on SDL2.  See mod_pygame_core.hpp.
#pragma once

#include "mod_pygame_display.hpp"
#include "mod_pygame_draw.hpp"
#include "mod_pygame_font.hpp"
#include "mod_pygame_image.hpp"
#include "mod_pygame_mask.hpp"
#include "mod_pygame_math.hpp"
#include "mod_pygame_mixer.hpp"
#include "mod_pygame_transform.hpp"

namespace py::pygame_locals {
using namespace py::pygame;
}

namespace py::pygame {
inline bool& started() {
  static bool on = false;
  return on;
}
inline Tuple<Int, Int> init() {
  int good = 0, bad = 0;
  const auto part = [&](auto start) {
    try {
      start(), ++good;
    } catch (const Raised&) {
      ++bad;
    }
  };
  part([] { pygame_display::init(); });
  part([] { SDL_InitSubSystem(SDL_INIT_JOYSTICK); });
  part([] { SDL_InitSubSystem(SDL_INIT_TIMER); });
  part([] { pygame_mixer::init(); });
  part([] { pygame_font::init(); });
  started() = true;
  return {Int(good), Int(bad)};
}
inline void quit() {
  pygame_mixer::quit();
  pygame_font::quit();
  pygame_display::quit();
  started() = false;
}
inline bool get_init() { return started(); }
inline Tuple<Int, Int, Int> get_sdl_version() {
  SDL_version v;
  SDL_GetVersion(&v);
  return {Int(v.major), Int(v.minor), Int(v.patch)};
}
inline Str get_error() { return SDL_GetError(); }
inline const Str ver = "2.6.1";
}  // namespace py::pygame
namespace py::pygame_version {
inline const Str ver = pygame::ver;
}
