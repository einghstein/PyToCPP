// pygame.image: pictures from and to files and bytes, with SDL2_image.
#pragma once

#if __has_include(<SDL2/SDL_image.h>)
#include <SDL2/SDL_image.h>
#else
#include <SDL_image.h>
#endif

#include <unistd.h>

#include <filesystem>
#include <fstream>

#include "mod_pygame_surface.hpp"

namespace py::pygame::core {
// The name in a str or a pathlib.Path; false for anything else, such as an open file.
inline bool read_path(const Any& file, std::string& out) {
  if (file.is_str()) return out = file.as_str().to_std(), true;
  if (file.object() && file.hasattr("__fspath__")) return out = file.call_method("__fspath__").as_str().to_std(), true;
  return false;
}
// The bytes of a file object (io.BytesIO, open(..., "rb")).
inline std::string read_file(const Any& file) {
  if (!file.object() || !file.hasattr("read")) throw_type_error("expected str, bytes or os.PathLike object, not " + type_name_std(file));
  const Any data = file.call_method("read");
  return std::string(cast<Bytes>(data).view());
}
inline std::string missing(const std::string& name) {
  if (name.starts_with('/')) return "No such file or directory: '" + name + "'.";
  std::error_code ignored;
  return "No file '" + name + "' found in working directory '" + std::filesystem::current_path(ignored).string() + "'.";
}
inline bool is_file(const std::string& name) {
  std::error_code ignored;
  return std::filesystem::exists(name, ignored) && !std::filesystem::is_directory(name, ignored) && ::access(name.c_str(), R_OK) == 0;
}
inline SDL_RWops* open_path(const std::string& name) {
  if (!is_file(name)) throw_error<FileNotFoundError>(missing(name));
  SDL_RWops* file = SDL_RWFromFile(name.c_str(), "rb");
  if (!file) fail_sdl();
  return file;
}
inline std::string extension(const std::string& name) {
  const auto dot = name.rfind('.');
  if (dot == std::string::npos || name.find('/', dot) != std::string::npos) return "";
  std::string out = name.substr(dot + 1);
  for (char& ch : out) ch = ch >= 'A' && ch <= 'Z' ? static_cast<char>(ch + 32) : ch;
  return out;
}
}  // namespace py::pygame::core

namespace py::pygame_image {
using pygame::Surface;

template <class F>
Ref<Surface> load(const F& file, const Str& namehint = "") {
  const Any x(file);
  std::string name, data;
  SDL_RWops* from;
  if (pygame::core::read_path(x, name)) {
    from = pygame::core::open_path(name);
  } else {
    data = pygame::core::read_file(x);
    from = SDL_RWFromConstMem(data.data(), static_cast<int>(data.size()));
    if (!from) pygame::core::fail_sdl();
  }
  const std::string hint = pygame::core::extension(namehint.to_std().empty() ? name : "x." + namehint.to_std());
  SDL_Surface* made = IMG_LoadTyped_RW(from, 1, hint.empty() ? nullptr : hint.c_str());
  if (!made) pygame::core::fail(IMG_GetError());
  if (!made->format->Amask) SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
  return Surface::of(made);
}
template <class F>
Ref<Surface> load_basic(const F& file) { return load(file); }

inline bool get_extended() { return true; }

// The same picture with 4 bytes R, G, B, A for each pixel.
inline SDL_Surface* rgba_copy(const Surface& of) {
  SDL_Surface* s = of.get();
  SDL_Surface* made = SDL_CreateRGBSurfaceWithFormat(0, s->w, s->h, 32, SDL_PIXELFORMAT_RGBA32);
  if (!made) pygame::core::fail_sdl();
  const pygame::core::Pixels lock(s);
  Uint32 key = 0;
  const bool keyed = SDL_GetColorKey(s, &key) == 0;
  for (int y = 0; y < s->h; ++y) {
    Uint8* to = pygame::core::row(made, y);
    for (int x = 0; x < s->w; ++x, to += 4) {
      const Uint32 v = pygame::core::pixel(s, x, y);
      SDL_GetRGBA(v, s->format, to, to + 1, to + 2, to + 3);
      if (keyed && v == key) to[3] = 0;
    }
  }
  return made;
}

inline Bytes tobytes(const Ref<Surface>& surface, const Str& format, const Any& flipped = false) {
  if (!surface) throw_type_error("argument 1 must be pygame.surface.Surface, not None");
  SDL_Surface* s = surface->get();
  const std::string f = format.to_std();
  const bool flip = bool_(flipped);
  std::string out;
  if (f == "P") {
    if (s->format->BytesPerPixel != 1) throw_error<ValueError>("Can only create \"P\" format data with 8bit Surfaces");
    for (int n = 0; n < s->h; ++n) out.append(reinterpret_cast<const char*>(pygame::core::row(s, flip ? s->h - 1 - n : n)), static_cast<std::size_t>(s->w));
    return Bytes(std::move(out));
  }
  const bool premultiplied = f == "RGBA_PREMULT" || f == "ARGB_PREMULT";
  if (premultiplied && !s->format->Amask) throw_error<ValueError>("Can only create pre-multiplied alpha bytes if the surface has per-pixel alpha");
  const std::string order = premultiplied ? f.substr(0, 4) : f;
  if (order != "RGB" && order != "RGBX" && order != "RGBA" && order != "ARGB" && order != "BGRA")
    throw_error<ValueError>("Unrecognized type of format");
  const pygame::core::Pixels lock(s);
  Uint32 key = 0;
  const bool keyed = SDL_GetColorKey(s, &key) == 0 && order == "RGBA";
  out.resize(static_cast<std::size_t>(s->w) * s->h * order.size());
  char* to = out.data();
  if (!keyed && !premultiplied && pygame::core::WholeBytes::of(s->format)) {
    int shifts[4] = {};
    Uint32 opaque = s->format->Amask ? 0 : 255;
    for (std::size_t k = 0; k < order.size(); ++k) {
      const char ch = order[k];
      shifts[k] = ch == 'R' ? s->format->Rshift : ch == 'G' ? s->format->Gshift : ch == 'B' ? s->format->Bshift : s->format->Amask ? s->format->Ashift : -1;
    }
    for (int n = 0; n < s->h; ++n) {
      const Uint8* from = pygame::core::row(s, flip ? s->h - 1 - n : n);
      for (int x = 0; x < s->w; ++x, from += 4) {
        Uint32 v;
        std::memcpy(&v, from, 4);
        for (std::size_t k = 0; k < order.size(); ++k) *to++ = static_cast<char>(shifts[k] < 0 ? opaque : v >> shifts[k]);
      }
    }
    return Bytes(std::move(out));
  }
  for (int n = 0; n < s->h; ++n)
    for (int x = 0; x < s->w; ++x) {
      const Uint32 v = pygame::core::pixel(s, x, flip ? s->h - 1 - n : n);
      SDL_Color c = pygame::core::raw_color(s->format, v);
      if (keyed) c.a = v == key ? 0 : 255;
      if (premultiplied) {
        const auto times = [&](Uint8 part) { return Uint8(((part + 1) * c.a) >> 8); };
        c.r = times(c.r), c.g = times(c.g), c.b = times(c.b);
      }
      for (const char ch : order) *to++ = static_cast<char>(ch == 'R' ? c.r : ch == 'G' ? c.g : ch == 'B' ? c.b : c.a);
    }
  return Bytes(std::move(out));
}
template <class D, class S>
Ref<Surface> frombytes(const D& bytes, const S& size, const Str& format, const Any& flipped = false) {
  Bytes data_kept;
  std::string_view data;
  if constexpr (std::same_as<D, Any>) data_kept = cast<Bytes>(bytes), data = data_kept.view();
  else data = bytes.view();
  pygame::core::Cell c;
  if (!pygame::core::read_cell(size, c)) throw_type_error("argument 2 must be sequence of 2 numbers");
  if (c.x < 1 || c.y < 1) throw_error<ValueError>("Resolution must be nonzero positive values");
  const std::string f = format.to_std();
  Uint32 kind;
  int each = 4;
  if (f == "P") kind = SDL_PIXELFORMAT_INDEX8, each = 1;
  else if (f == "RGB") kind = pygame::core::format_of(24, false), each = 3;
  else if (f == "RGBA") kind = SDL_PIXELFORMAT_RGBA32;
  else if (f == "RGBX") kind = SDL_BYTEORDER == SDL_LIL_ENDIAN ? SDL_PIXELFORMAT_BGR888 : SDL_PIXELFORMAT_RGBX8888;
  else if (f == "ARGB") kind = SDL_PIXELFORMAT_ARGB32;
  else if (f == "BGRA") kind = SDL_PIXELFORMAT_BGRA32;
  else throw_error<ValueError>("Unrecognized type of format");
  if (data.size() != static_cast<std::size_t>(c.x) * c.y * each) throw_error<ValueError>("Bytes length does not equal format and resolution size");
  SDL_Surface* made = SDL_CreateRGBSurfaceWithFormat(0, c.x, c.y, each * 8, kind);
  if (!made) pygame::core::fail_sdl();
  const bool flip = bool_(flipped);
  for (int y = 0; y < c.y; ++y) {
    const auto* from = reinterpret_cast<const Uint8*>(data.data()) + static_cast<std::size_t>(flip ? c.y - 1 - y : y) * c.x * each;
    Uint8* to = pygame::core::row(made, y);
    if (each == 3) {
      for (int x = 0; x < c.x; ++x, from += 3) pygame::core::set_pixel(made, x, y, SDL_MapRGB(made->format, from[0], from[1], from[2]));
    } else {
      std::memcpy(to, from, static_cast<std::size_t>(c.x) * each);
    }
  }
  if (!made->format->Amask) SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
  return Surface::of(made);
}
template <class D, class S>
Ref<Surface> frombuffer(const D& buffer, const S& size, const Str& format) {
  if (type_name(buffer) != "bytes") pygame::core::fail("frombuffer() shares the memory of a " + type_name(buffer).to_std() + ", which PyToCPP cannot; use frombytes()");
  Bytes data;
  if constexpr (std::same_as<D, Any>) data = cast<Bytes>(buffer);
  else data = buffer;
  pygame::core::Cell c;
  if (!pygame::core::read_cell(size, c)) throw_type_error("argument 2 must be sequence of 2 numbers");
  if (c.x < 1 || c.y < 1) throw_error<ValueError>("Resolution must be nonzero positive values");
  const std::string f = format.to_std();
  static const std::pair<const char*, Uint32> kinds[] = {{"P", SDL_PIXELFORMAT_INDEX8}, {"RGB", SDL_PIXELFORMAT_RGB24}, {"BGR", SDL_PIXELFORMAT_BGR24}, {"BGRA", SDL_PIXELFORMAT_BGRA32},
                                                         {"RGBA", SDL_PIXELFORMAT_RGBA32}, {"RGBX", SDL_BYTEORDER == SDL_LIL_ENDIAN ? SDL_PIXELFORMAT_BGR888 : SDL_PIXELFORMAT_RGBX8888},
                                                         {"ARGB", SDL_PIXELFORMAT_ARGB32}};
  for (const auto& [name, kind] : kinds) {
    if (f != name) continue;
    const int each = f == "P" ? 1 : f.size() == 3 ? 3 : 4;
    if (data.view().size() != static_cast<std::size_t>(c.x) * c.y * each) throw_error<ValueError>("Buffer length does not equal format and resolution size");
    std::string memory(data.view());
    memory.reserve(64);  // never inside the string object, which moves
    SDL_Surface* made = SDL_CreateRGBSurfaceWithFormatFrom(memory.data(), c.x, c.y, each * 8, c.x * each, kind);
    if (!made) pygame::core::fail_sdl();
    if (!made->format->Amask) SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
    auto out = Surface::of(made);
    out->memory = std::move(memory);
    return out;
  }
  throw_error<ValueError>("Unrecognized type of format");
}

// What SDL and SDL_image write, as bytes.
struct Written {
  std::string data;
  std::size_t at = 0;
  SDL_RWops* file() {
    SDL_RWops* f = SDL_AllocRW();
    if (!f) pygame::core::fail_sdl();
    f->type = SDL_RWOPS_UNKNOWN;
    f->hidden.unknown.data1 = this;
    const auto self = [](SDL_RWops* x) { return static_cast<Written*>(x->hidden.unknown.data1); };
    static const auto of = self;
    f->size = [](SDL_RWops* x) { return static_cast<Sint64>(of(x)->data.size()); };
    f->seek = [](SDL_RWops* x, Sint64 by, int from) {
      Written* w = of(x);
      const Sint64 to = by + (from == 0 ? 0 : from == 1 ? static_cast<Sint64>(w->at) : static_cast<Sint64>(w->data.size()));
      if (to < 0) return Sint64{-1};
      w->at = static_cast<std::size_t>(to);
      return to;
    };
    f->read = [](SDL_RWops*, void*, std::size_t, std::size_t) { return std::size_t{0}; };
    f->write = [](SDL_RWops* x, const void* from, std::size_t size, std::size_t count) {
      Written* w = of(x);
      const std::size_t n = size * count;
      if (w->data.size() < w->at + n) w->data.resize(w->at + n);
      if (n) std::memcpy(w->data.data() + w->at, from, n);
      w->at += n;
      return count;
    };
    f->close = [](SDL_RWops* x) { return SDL_FreeRW(x), 0; };
    return f;
  }
};
inline std::string tga(SDL_Surface* s) {  // not compressed
  const bool alpha = s->format->Amask != 0;
  std::string out(18, '\0');
  out[2] = 2, out[12] = static_cast<char>(s->w), out[13] = static_cast<char>(s->w >> 8), out[14] = static_cast<char>(s->h), out[15] = static_cast<char>(s->h >> 8);
  if (const SDL_Palette* palette = s->format->palette) {
    out[1] = 1, out[2] = 1, out[5] = static_cast<char>(palette->ncolors), out[6] = static_cast<char>(palette->ncolors >> 8), out[7] = 24, out[16] = 8, out[17] = 0x20;
    for (int i = 0; i < palette->ncolors; ++i) {
      const SDL_Color c = palette->colors[i];
      out += static_cast<char>(c.b), out += static_cast<char>(c.g), out += static_cast<char>(c.r);
    }
    const pygame::core::Pixels lock(s);
    for (int y = 0; y < s->h; ++y) out.append(reinterpret_cast<const char*>(pygame::core::row(s, y)), static_cast<std::size_t>(s->w));
    return out;
  }
  out[16] = alpha ? 32 : 24, out[17] = alpha ? 0x28 : 0x20;
  // pygame blits line after line into one line: a clear picture is blended with what is there.
  SDL_Surface* line = SDL_CreateRGBSurfaceWithFormat(0, s->w, 1, 32, pygame::core::format_of(32, alpha));
  if (!line) pygame::core::fail_sdl();
  for (int y = 0; y < s->h; ++y) {
    SDL_Rect from{0, y, s->w, 1};
    SDL_BlitSurface(s, &from, line, nullptr);
    for (int x = 0; x < s->w; ++x) {
      const SDL_Color c = pygame::core::color_at(line, x, 0);
      out += static_cast<char>(c.b), out += static_cast<char>(c.g), out += static_cast<char>(c.r);
      if (alpha) out += static_cast<char>(c.a);
    }
  }
  SDL_FreeSurface(line);
  return out;
}

template <class F>
void save(const Ref<Surface>& surface, const F& file, const Str& namehint = "") {
  if (!surface) throw_type_error("argument 1 must be pygame.surface.Surface, not None");
  const Any to(file);
  std::string name;
  const bool named = pygame::core::read_path(to, name);
  if (!named && (!to.object() || !to.hasattr("write"))) throw_type_error("not a file object");
  const std::string kind = pygame::core::extension(namehint.to_std().empty() ? name : "x." + namehint.to_std());
  SDL_Surface* s = surface->get();
  Written made;
  int bad = 0;
  if (kind == "png" || kind == "jpg" || kind == "jpeg") {
    const bool png = kind == "png";
    const pygame::core::Pixels lock(s);
    SDL_Surface* as_is = png && s->format->palette ? s : png && s->format->Amask ? rgba_copy(*surface) : SDL_ConvertSurfaceFormat(s, SDL_PIXELFORMAT_RGB24, 0);
    if (!as_is) pygame::core::fail_sdl();
    bad = png ? IMG_SavePNG_RW(as_is, made.file(), 1) : IMG_SaveJPG_RW(as_is, made.file(), 1, 85);
    if (as_is != s) SDL_FreeSurface(as_is);
  } else if (kind == "bmp") {
    bad = SDL_SaveBMP_RW(s, made.file(), 1);
  } else {  // what pygame writes for every other name
    made.data = tga(s);
  }
  if (bad < 0) pygame::core::fail_sdl();
  if (!named) {
    to.call_method("write", Bytes(std::move(made.data)));
    return;
  }
  std::ofstream out(name, std::ios::binary);
  if (!out) pygame::core::fail("Couldn't open " + name + ": " + std::strerror(errno));
  if (!out.write(made.data.data(), static_cast<std::streamsize>(made.data.size())).flush()) pygame::core::fail("Couldn't write " + name);
}
}  // namespace py::pygame_image
