// pygame.font: text as pictures, with SDL2_ttf.
#pragma once

#if __has_include(<SDL2/SDL_ttf.h>)
#include <SDL2/SDL_ttf.h>
#else
#include <SDL_ttf.h>
#endif

#include "mod_pygame_image.hpp"

namespace py::pygame {
class Font;

namespace core {
inline std::vector<Font*>& open_fonts() {  // font.quit() closes them all
  static auto* all = new std::vector<Font*>;
  return *all;
}
inline void need_fonts() { if (!TTF_WasInit()) fail("font not initialized"); }

// ---- Where the fonts are -----------------------------------------------------------------
struct FontFile {
  bool bold, italic;
  std::string file;
};
using FontFamily = std::vector<FontFile>;
struct SystemFonts {
  std::vector<std::pair<std::string, FontFamily>> families;  // in the order of fc-list
  const FontFamily* find(const std::string& name) const {
    for (const auto& [known, files] : families) if (known == name) return &files;
    return nullptr;
  }
};
inline std::string plain_name(const Str& name) {  // "DejaVu Sans" -> "dejavusans"
  std::string out;
  for (Str ch : name) if (ch.isalnum()) out += ch.lower().to_std();
  return out;
}
inline const SystemFonts& system_fonts() {
  static const SystemFonts* found = [] {
    auto* all = new SystemFonts;
    std::string text;
    if (FILE* list = ::popen("fc-list 2>/dev/null", "r")) {
      char part[4096];
      while (const std::size_t n = std::fread(part, 1, sizeof part, list)) text.append(part, n);
      ::pclose(list);
    }
    std::size_t at = 0;
    while (at < text.size()) {  // file: family,family:style=Bold,...
      const std::size_t end = std::min(text.find('\n', at), text.size());
      const std::string line = text.substr(at, end - at);
      at = end + 1;
      const auto colon = line.find(':'), second = colon == std::string::npos ? colon : line.find(':', colon + 1);
      if (second == std::string::npos) continue;
      const std::string file = line.substr(0, colon), style = line.substr(second + 1), ending = extension(file);
      if (ending != "ttf" && ending != "ttc" && ending != "otf") continue;
      std::string family = line.substr(colon + 1, second - colon - 1);
      family.erase(0, std::min(family.find_first_not_of(" ,"), family.size()));
      family = family.substr(0, family.find(','));
      if (family.empty()) family = std::filesystem::path(file).stem().string();
      const std::string name = plain_name(family);
      const bool bold = style.find("Bold") != std::string::npos;
      const bool italic = style.find("Italic") != std::string::npos || style.find("Oblique") != std::string::npos;
      auto place = std::find_if(all->families.begin(), all->families.end(), [&](const auto& f) { return f.first == name; });
      if (place == all->families.end()) place = all->families.insert(place, {name, {}});
      auto same = std::find_if(place->second.begin(), place->second.end(), [&](const FontFile& f) { return f.bold == bold && f.italic == italic; });
      if (same != place->second.end()) same->file = file;
      else place->second.push_back({bold, italic, file});
    }
    return all;
  }();
  return *found;
}
// The fonts of a name, or those of a font that looks like it: Arial becomes FreeSans.
inline const FontFamily* family_of(const std::string& name) {
  if (const auto* exact = system_fonts().find(name)) return exact;
  static const std::vector<std::vector<std::string>> alike = {
      {"monospace", "misc-fixed", "courier", "couriernew", "console", "fixed", "mono", "freemono", "bitstreamverasansmono", "verasansmono", "monotype",
       "lucidaconsole", "consolas", "dejavusansmono", "liberationmono"},
      {"sans", "arial", "helvetica", "swiss", "freesans", "bitstreamverasans", "verasans", "verdana", "tahoma", "calibri", "gillsans", "segoeui",
       "trebuchetms", "ubuntu", "dejavusans", "liberationsans"},
      {"serif", "times", "freeserif", "bitstreamveraserif", "roman", "timesroman", "timesnewroman", "dutch", "veraserif", "georgia", "cambria",
       "constantia", "dejavuserif", "liberationserif"},
      {"wingdings", "wingbats"},
      {"comicsansms", "comicsans"}};
  for (const auto& group : alike)
    if (std::find(group.begin(), group.end(), name) != group.end())
      for (const auto& other : group)
        if (const auto* found = system_fonts().find(other)) return found;
  return nullptr;
}
inline const std::string* style_of(const FontFamily& family, bool bold, bool italic) {
  for (const auto& f : family) if (f.bold == bold && f.italic == italic) return &f.file;
  return nullptr;
}
// pygame's own font.  It belongs to pygame and not to the program, so it is searched.
inline const std::string& own_font() {
  static const std::string* found = [] {
    std::error_code ignored;
    std::vector<std::filesystem::path> places;
    const auto program = std::filesystem::read_symlink("/proc/self/exe", ignored);
    if (!program.empty()) places.push_back(program.parent_path() / "freesansbold.ttf");
    const char* home = std::getenv("HOME");
    for (const std::string& root : {std::string("/usr/lib"), std::string("/usr/local/lib"), home ? home + std::string("/.local/lib") : std::string()}) {
      if (root.empty()) continue;
      for (const auto& entry : std::filesystem::directory_iterator(root, ignored)) {
        if (!entry.path().filename().string().starts_with("python3")) continue;
        for (const char* packages : {"dist-packages", "site-packages"}) places.push_back(entry.path() / packages / "pygame" / "freesansbold.ttf");
      }
    }
    places.push_back("/usr/share/fonts/truetype/freefont/FreeSansBold.ttf");
    places.push_back("/usr/share/fonts/gnu-free/FreeSansBold.ttf");
    for (const auto& place : places)
      if (std::filesystem::exists(place, ignored)) return new std::string(place.string());
    for (const char* name : {"freesans", "sans"})
      if (const auto* family = family_of(name)) {
        const std::string* file = style_of(*family, true, false);
        return new std::string(file ? *file : family->front().file);
      }
    return new std::string;
  }();
  if (found->empty()) fail("no font found: put pygame's freesansbold.ttf next to the program");
  return *found;
}
inline std::string read_text(const Any& text) {
  if (text.is_str() && text.as_str().isascii()) return text.as_str().to_std();
  if (text.is_str()) return std::string(cast<Bytes>(text.call_method("encode")).view());
  if (const auto* b = as<BytesObj>(text)) return std::string(b->view());
  throw_type_error("text must be a unicode or bytes");
}
// Pictures of the last texts, as games write the same ones in every frame.  Only copies leave it.
class KeptTexts {
 public:
  struct Key {
    std::string text;
    Uint32 color;
    int style;
    bool operator==(const Key&) const = default;
  };
  KeptTexts() = default;
  KeptTexts(const KeptTexts&) = delete;
  KeptTexts& operator=(const KeptTexts&) = delete;
  ~KeptTexts() { clear(); }
  void clear() {
    for (const Kept& one : all_) SDL_FreeSurface(one.picture);
    all_.clear();
  }
  SDL_Surface* find(const Key& key) {  // a new picture, or null
    for (Kept& one : all_)
      if (one.key == key) return one.used = ++now_, copy(one.picture);
    return nullptr;
  }
  void keep(Key key, SDL_Surface* made) {
    if (made->format->BytesPerPixel != 4 || static_cast<std::int64_t>(made->w) * made->h > 50000) return;
    SDL_Surface* picture = copy(made);
    if (!picture) return;
    if (all_.size() < 32) {
      all_.push_back({std::move(key), picture, ++now_});
      return;
    }
    Kept& oldest = *std::ranges::min_element(all_, {}, &Kept::used);
    SDL_FreeSurface(oldest.picture);
    oldest = {std::move(key), picture, ++now_};
  }

 private:
  struct Kept {
    Key key;
    SDL_Surface* picture;
    std::uint64_t used;
  };
  std::vector<Kept> all_;
  std::uint64_t now_ = 0;

  static SDL_Surface* copy(const SDL_Surface* of) {  // made like SDL_ttf makes it, with the same pitch
    const std::size_t size = static_cast<std::size_t>(of->pitch) * static_cast<std::size_t>(of->h);
    void* pixels = SDL_SIMDAlloc(size + 16);
    if (!pixels) return nullptr;
    SDL_Surface* made = SDL_CreateRGBSurfaceWithFormatFrom(pixels, of->w, of->h, 32, of->pitch, of->format->format);
    if (!made) return SDL_SIMDFree(pixels), nullptr;
    made->flags = (made->flags & ~static_cast<Uint32>(SDL_PREALLOC)) | SDL_SIMD_ALIGNED;
    std::memcpy(pixels, of->pixels, size);
    SDL_BlendMode mode = SDL_BLENDMODE_NONE;
    SDL_GetSurfaceBlendMode(const_cast<SDL_Surface*>(of), &mode);
    SDL_SetSurfaceBlendMode(made, mode);
    return made;
  }
};
}  // namespace core

class Font final : public core::Base {
 public:
  template <class F = NoneType>
  explicit Font(const F& file = F(), const Int& size = 12) {
    core::need_fonts();
    int points = core::narrow(size);
    const Any x(file);
    std::string name;
    SDL_RWops* from;
    if (x.is_none()) {
      points = static_cast<int>(points * .6875);
      from = core::open_path(core::own_font());
    } else if (core::read_path(x, name)) {
      from = core::open_path(name == "freesansbold.ttf" && ::access(name.c_str(), F_OK) != 0 ? core::own_font() : name);
    } else {
      if (!x.object() || !x.hasattr("read")) throw_type_error("not a file object");
      data_ = core::read_file(x);
      from = SDL_RWFromConstMem(data_.data(), static_cast<int>(data_.size()));
      if (!from) core::fail_sdl();
    }
    font_ = TTF_OpenFontRW(from, 1, std::max(points, 1));
    if (!font_) core::fail(TTF_GetError());
    core::open_fonts().push_back(this);
  }
  Font(const Font&) = delete;
  Font& operator=(const Font&) = delete;
  ~Font() override { close(); }
  void close() {
    if (!font_) return;
    TTF_CloseFont(font_), font_ = nullptr;
    kept_.clear();
    std::erase(core::open_fonts(), this);
  }

  template <class T, class C, class B = NoneType>
  Ref<Surface> render(const T& text, const Any& antialias, const C& color, const B& background = B()) {
    TTF_Font* f = get();
    const SDL_Color ink = read_ink(color);
    const Any words(text), behind(background);
    SDL_Color ground{};
    if (!behind.is_none()) ground = read_ink(behind);
    const std::string line = words.is_none() ? std::string() : core::read_text(words);
    if (line.find('\0') != std::string::npos) throw_error<ValueError>("A null character was found in the text");
    if (line.empty()) {
      SDL_Surface* made = SDL_CreateRGBSurface(0, 0, TTF_FontHeight(f), 32, 0xff0000, 0xff00, 0xff, 0);
      if (!made) core::fail_sdl();
      SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
      return Surface::of(made);
    }
    const bool smooth = bool_(antialias), usual = smooth && behind.is_none();
    core::KeptTexts::Key key;
    if (usual) {
      key = {line, Uint32(ink.r) << 16 | Uint32(ink.g) << 8 | ink.b, TTF_GetFontStyle(f)};
      if (SDL_Surface* known = kept_.find(key)) return Surface::of(known);
    }
    SDL_Surface* made = !smooth ? TTF_RenderUTF8_Solid(f, line.c_str(), ink)
                        : behind.is_none() ? TTF_RenderUTF8_Blended(f, line.c_str(), ink) : TTF_RenderUTF8_Shaded(f, line.c_str(), ink, ground);
    if (!made) core::fail(TTF_GetError());
    if (!smooth && !behind.is_none() && made->format->palette) {
      SDL_SetColorKey(made, SDL_FALSE, 0);
      SDL_SetPaletteColors(made->format->palette, &ground, 0, 1);
    }
    if (!made->format->Amask) SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
    if (usual) kept_.keep(std::move(key), made);
    return Surface::of(made);
  }
  template <class T>
  Tuple<Int, Int> size(const T& text) {
    int w = 0, h = 0;
    if (TTF_SizeUTF8(get(), core::read_text(Any(text)).c_str(), &w, &h) != 0) core::fail(TTF_GetError());
    return core::pair(w, h);
  }
  template <class T>
  List<Any> metrics(const T& text) {
    TTF_Font* f = get();
    const Any x(text);
    if (!x.is_str() && !core::as<BytesObj>(x)) throw_type_error("text must be a unicode or bytes");
    auto out = List<Any>::make();
    for (Str ch : x.is_str() ? x.as_str() : cast<Bytes>(x).decode()) {
      int x0, x1, y0, y1, advance;
      const auto code = ord(ch).to_i64();
      if (code > 0xffff || TTF_GlyphMetrics(f, static_cast<Uint16>(code), &x0, &x1, &y0, &y1, &advance) != 0) out.append(None);
      else out.append(Any(Tuple<Int, Int, Int, Int, Int>{Int(x0), Int(x1), Int(y0), Int(y1), Int(advance)}));
    }
    return out;
  }
  Int get_height() { return Int(TTF_FontHeight(get())); }
  Int get_linesize() { return Int(TTF_FontLineSkip(get())); }
  Int get_ascent() { return Int(TTF_FontAscent(get())); }
  Int get_descent() { return Int(TTF_FontDescent(get())); }
  void set_script(const Str& code) {
    if (len(code) != 4) throw_error<ValueError>("script code must be exactly 4 characters");
    kept_.clear();
    if (TTF_SetFontScriptName(get(), code.to_std().c_str()) != 0) core::fail(TTF_GetError());
  }

  bool bold() { return has(TTF_STYLE_BOLD); }
  bool italic() { return has(TTF_STYLE_ITALIC); }
  bool underline() { return has(TTF_STYLE_UNDERLINE); }
  bool strikethrough() { return has(TTF_STYLE_STRIKETHROUGH); }
  void set_bold(const Any& on) { set(TTF_STYLE_BOLD, on); }
  void set_italic(const Any& on) { set(TTF_STYLE_ITALIC, on); }
  void set_underline(const Any& on) { set(TTF_STYLE_UNDERLINE, on); }
  void set_strikethrough(const Any& on) { set(TTF_STYLE_STRIKETHROUGH, on); }
  bool get_bold() { return bold(); }
  bool get_italic() { return italic(); }
  bool get_underline() { return underline(); }
  bool get_strikethrough() { return strikethrough(); }

  void py_setattr(std::string_view name, const Any& value) override {
    if (name == "bold") set_bold(value);
    else if (name == "italic") set_italic(value);
    else if (name == "underline") set_underline(value);
    else if (name == "strikethrough") set_strikethrough(value);
    else no_attribute(name, core::kNoDict);
  }
  Any py_call_method(std::string_view name, const Args& args) override {
    using A = const BoundArgs&;
    using core::with_args;
    if (name == "render") return with_args(name, args, 3, {"text", "antialias", "color", "background"}, [&](A a) { return render(a[0], a[1], a[2], a.has(3) ? a[3] : Any(None)); });
    if (name == "size") return with_args(name, args, 1, {"text"}, [&](A a) { return size(a[0]); });
    if (name == "metrics") return with_args(name, args, 1, {"text"}, [&](A a) { return metrics(a[0]); });
    if (name == "get_height") return with_args(name, args, 0, {}, [&](A) { return get_height(); });
    if (name == "get_linesize") return with_args(name, args, 0, {}, [&](A) { return get_linesize(); });
    if (name == "get_ascent") return with_args(name, args, 0, {}, [&](A) { return get_ascent(); });
    if (name == "get_descent") return with_args(name, args, 0, {}, [&](A) { return get_descent(); });
    if (name == "set_script") return with_args(name, args, 1, {"script_code"}, [&](A a) { set_script(a.get<Str>(0)); });
    if (name == "get_bold") return with_args(name, args, 0, {}, [&](A) { return bold(); });
    if (name == "get_italic") return with_args(name, args, 0, {}, [&](A) { return italic(); });
    if (name == "get_underline") return with_args(name, args, 0, {}, [&](A) { return underline(); });
    if (name == "get_strikethrough") return with_args(name, args, 0, {}, [&](A) { return strikethrough(); });
    if (name == "set_bold") return with_args(name, args, 1, {"value"}, [&](A a) { set_bold(a[0]); });
    if (name == "set_italic") return with_args(name, args, 1, {"value"}, [&](A a) { set_italic(a[0]); });
    if (name == "set_underline") return with_args(name, args, 1, {"value"}, [&](A a) { set_underline(a[0]); });
    if (name == "set_strikethrough") return with_args(name, args, 1, {"value"}, [&](A a) { set_strikethrough(a[0]); });
    return Base::py_call_method(name, args);
  }

 private:
  TTF_Font* font_ = nullptr;
  core::KeptTexts kept_;
  std::string data_;  // of a font from a file object: SDL_ttf goes on reading it

  TTF_Font* get() const {
    if (!font_) core::fail("Library not initialized");
    return font_;
  }
  bool has(int style) const { return (TTF_GetFontStyle(get()) & style) != 0; }
  void set(int style, const Any& on) {
    const int now = TTF_GetFontStyle(get());
    TTF_SetFontStyle(font_, bool_(on) ? now | style : now & ~style);
  }
  template <class C>
  static SDL_Color read_ink(const C& color) {
    const Any x(color);
    SDL_Color c;
    if (x.is_none()) throw_type_error("invalid color argument");
    if (core::is_int(x)) c = Ref<Color>(new Color(x.as_int()))->c;
    else if (!core::read_color(x, c)) throw_type_error("invalid color argument");
    c.a = 255;
    return c;
  }
  std::string_view shown_type() const override { return "pygame.font.Font"; }
  std::string_view names() const override {
    return " render size metrics get_height get_linesize get_ascent get_descent set_script get_bold get_italic get_underline get_strikethrough"
           " set_bold set_italic set_underline set_strikethrough ";
  }
  bool read(std::string_view name, Any& out) override {
    if (name == "bold") return out = bold(), true;
    if (name == "italic") return out = italic(), true;
    if (name == "underline") return out = underline(), true;
    if (name == "strikethrough") return out = strikethrough(), true;
    return false;
  }
};
}  // namespace py::pygame

namespace py::pygame_font {
using pygame::Font;

inline void init() { if (!TTF_WasInit() && TTF_Init() != 0) pygame::core::fail(TTF_GetError()); }
inline void quit() {
  while (!pygame::core::open_fonts().empty()) pygame::core::open_fonts().back()->close();
  while (TTF_WasInit()) TTF_Quit();
}
inline bool get_init() { return TTF_WasInit() != 0; }
inline Str get_default_font() { return "freesansbold.ttf"; }
inline List<Str> get_fonts() {
  auto out = List<Str>::make();
  for (const auto& [name, files] : pygame::core::system_fonts().families) out.append(Str(name));
  return out;
}

// The names of "arial,verdana", b"arial" or ["arial", "verdana"].
inline std::vector<std::string> font_names(const Any& name) {
  std::vector<std::string> out;
  const auto add = [&](const Str& all) { for (Str one : all.split(",")) out.push_back(pygame::core::plain_name(one)); };
  const auto text = [](const Any& x) { return x.is_str() ? x.as_str() : cast<Bytes>(x).decode(); };
  if (name.is_str() || pygame::core::as<BytesObj>(name)) add(text(name));
  else for (Any one : iter_any(name)) out.push_back(pygame::core::plain_name(text(one)));
  return out;
}
inline Str match_font(const Any& name, const Any& bold = false, const Any& italic = false) {
  bool heavy = bool_(bold), slanted = bool_(italic);
  for (const auto& one : font_names(name)) {
    const auto* family = pygame::core::family_of(one);
    if (!family) continue;
    for (;;) {
      if (const auto* file = pygame::core::style_of(*family, heavy, slanted)) return Str(*file);
      if (slanted) slanted = false;
      else if (heavy) heavy = false;
      else return Str(family->front().file);
    }
  }
  return None;
}
inline Ref<Font> SysFont(const Any& name, const Int& size, const Any& bold = false, const Any& italic = false) {
  const bool heavy = bool_(bold), slanted = bool_(italic);
  bool got_bold = false, got_italic = false;
  Any file;
  if (bool_(name))
    for (const auto& one : font_names(name)) {
      const auto* family = pygame::core::family_of(one);
      if (!family) continue;
      const std::string *plain = pygame::core::style_of(*family, false, false), *wanted = pygame::core::style_of(*family, heavy, slanted);
      if (!wanted && !plain) {
        wanted = &family->front().file;
        got_bold = family->front().bold, got_italic = family->front().italic;
      } else if (!wanted) {
        wanted = plain;
      } else if (wanted != plain) {
        got_bold = heavy, got_italic = slanted;
      }
      file = Str(*wanted);
      break;
    }
  auto made = Ref<Font>(new Font(file, size));
  if (heavy && !got_bold) made->set_bold(true);
  if (slanted && !got_italic) made->set_italic(true);
  return made;
}
}  // namespace py::pygame_font
