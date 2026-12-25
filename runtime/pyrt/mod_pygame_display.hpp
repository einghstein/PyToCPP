// pygame.display, pygame.event, pygame.key, pygame.mouse and pygame.time.
#pragma once

#include <cstdlib>
#include <deque>
#include <optional>
#include <set>

#include "mod_pygame_names.hpp"
#include "mod_pygame_surface.hpp"

namespace py::pygame {
namespace core {
inline bool video_on() { return SDL_WasInit(SDL_INIT_VIDEO) != 0; }
inline void need_video() { if (!video_on()) fail("video system not initialized"); }
inline void need_window() {
  need_video();
  if (!window()) fail("Display mode not set");
}

// What the window needs besides its surface.
struct Display {
  SDL_Renderer* renderer = nullptr;  // only with SCALED
  SDL_Texture* texture = nullptr;
  Uint32 flags = 0;
  std::string title = "pygame window";
  Ref<Surface> icon;
};
inline Display& display() {
  static Display* d = new Display;  // never destroyed: programs end in any order
  return *d;
}
inline void drop_window() {
  Display& d = display();
  if (screen()) screen()->release();
  screen() = Ref<Surface>(None);
  if (d.texture) SDL_DestroyTexture(d.texture);
  if (d.renderer) SDL_DestroyRenderer(d.renderer);
  if (window()) SDL_DestroyWindow(window());
  d.texture = nullptr, d.renderer = nullptr, window() = nullptr;
}
// Window coordinates to those of a SCALED picture.
inline Cell to_picture(int x, int y) {
  if (!display().renderer || !screen() || !screen()->s) return {x, y};
  float fx, fy;
  SDL_RenderWindowToLogical(display().renderer, x, y, &fx, &fy);
  return {std::clamp(static_cast<int>(fx), 0, screen()->s->w - 1), std::clamp(static_cast<int>(fy), 0, screen()->s->h - 1)};
}
inline Cell to_window(int x, int y) {
  if (!display().renderer) return {x, y};
  int wx, wy;
  SDL_RenderLogicalToWindow(display().renderer, static_cast<float>(x), static_cast<float>(y), &wx, &wy);
  return {wx, wy};
}
}  // namespace core

namespace core {
inline Dict<Str, Any> named_values(const Any& dict) {  // a dict with any type of keys and values
  auto out = Dict<Str, Any>::make();
  if (type_name_std(dict) != "dict") throw_type_error("argument 2 must be dict, not " + type_name_std(dict));
  for (const Any& key : iter_any(dict)) {
    if (!key.is_str()) throw_type_error("the names of event attributes must be strings");
    out.set(key.as_str(), py::index(dict, key));
  }
  return out;
}
}  // namespace core

// ---- Events ------------------------------------------------------------------------------
class Event final : public core::Base {
 public:
  int kind;
  Dict<Str, Any> values;

  Event(int kind, Dict<Str, Any> values) : kind(kind), values(std::move(values)) {}
  template <class D = NoneType>
  explicit Event(const Int& type, const D& dict = D(), const Dict<Str, Any>& named = Dict<Str, Any>::make())
      : kind(core::narrow(type)), values(Dict<Str, Any>::make()) {
    if constexpr (!std::same_as<D, NoneType>) {
      if (!is_none(dict)) values.update(core::named_values(Any(dict)));
    }
    values.update(named);
    if (values.contains(Str("type"))) throw_error<ValueError>("redundant type field in event dict");
  }

  Int type() const { return Int(kind); }
  Dict<Str, Any> dict() const { return values; }
  // An attribute that events of SDL always have with this type.
  template <class T>
  T typed(const char* name) const {
    const Any v = named(name);
    T out{};
    if (!has_type(v, out))
      throw_type_error("event." + std::string(name) + " is a " + type_name_std(v) + " in this event, not what pygame's own events have; read it with getattr(event, '" + name + "')");
    return out;
  }
#define PYRT_EVENT_VALUE(T, name) \
  T name() const { return typed<T>(#name); }
  PYRT_EVENT_VALUE(Int, key)
  PYRT_EVENT_VALUE(Int, mod)
  PYRT_EVENT_VALUE(Int, scancode)
  PYRT_EVENT_VALUE(Int, button)
  PYRT_EVENT_VALUE(Int, w)
  PYRT_EVENT_VALUE(Int, h)
  PYRT_EVENT_VALUE(Int, gain)
  PYRT_EVENT_VALUE(Int, state)
  PYRT_EVENT_VALUE(Str, unicode)
  using Pair = Tuple<Int, Int>;
  using Three = Tuple<Int, Int, Int>;
  PYRT_EVENT_VALUE(Pair, pos)
  PYRT_EVENT_VALUE(Pair, rel)
  PYRT_EVENT_VALUE(Pair, size)
  PYRT_EVENT_VALUE(Three, buttons)
#undef PYRT_EVENT_VALUE
  Any named(std::string_view name) const {
    const Str key(name);
    if (!values.contains(key)) no_attribute(name);
    return values[key];
  }

  Str py_repr() override;
  Str py_str() override { return py_repr(); }
  bool py_eq(const Any& other) override {
    const Event* e = core::as<Event>(other);
    return e && e->kind == kind && Any(values) == Any(e->values);
  }
  Int py_hash() override { unhashable(); }
  void py_setattr(std::string_view name, const Any& value) override { values.set(Str(name), value); }

 private:
  static bool has_type(const Any& v, Int& out) { return v.is_int() || v.is_bool() ? (out = v.as_int(), true) : false; }
  static bool has_type(const Any& v, double& out) { return v.is_float() ? (out = v.as_float(), true) : false; }
  static bool has_type(const Any& v, bool& out) { return v.is_bool() ? (out = v.as_bool(), true) : false; }
  static bool has_type(const Any& v, Str& out) { return v.is_str() ? (out = v.as_str(), true) : false; }
  template <class... T>
  static bool has_type(const Any& v, Tuple<T...>& out) {
    if (type_name_std(v) != "tuple" || core::length(v) != sizeof...(T)) return false;
    return [&]<std::size_t... I>(std::index_sequence<I...>) { return (has_type(core::item(v, I), get<I>(out)) && ...); }(std::index_sequence_for<T...>());
  }
  std::string_view shown_type() const override { return "pygame.event.Event"; }
  std::string_view names() const override { return " "; }
  bool read(std::string_view name, Any& out) override {
    if (name == "type") return out = type(), true;
    if (name == "dict" || name == "__dict__") return out = values, true;
    const Str key(name);
    if (!values.contains(key)) return false;
    return out = values[key], true;
  }
};

namespace core {
inline const char* event_name(int kind) {
  const auto* end = std::end(kEventNames);
  const auto* found = std::lower_bound(std::begin(kEventNames), end, kind, [](const Named& a, int k) { return a.code < k; });
  if (found != end && found->code == kind) return found->name;
  return kind >= USEREVENT.to_i64() && kind < NUMEVENTS.to_i64() ? "UserEvent" : "Unknown";
}

struct Events {
  std::deque<Ref<Event>> queue;
  std::set<int> blocked;
  std::string unicode[SDL_NUM_SCANCODES];  // what a key wrote when it went down
  int repeat_delay = 0, repeat_interval = 0;
  Uint32 posted = 0, timer = 0;            // our own SDL events: "look at the queue", "a timer rang"
  int next_custom = 32867;
};
inline Events& events() {
  static Events* e = new Events;
  return *e;
}
struct Timer {
  Ref<Event> event;
  int kind = 0, left = 0;  // left: how often it still rings, 0 for ever
  SDL_TimerID id = 0;
  std::uintptr_t number = 0;
};
inline std::vector<Timer>& timers() {
  static auto* t = new std::vector<Timer>;
  return *t;
}

inline void enqueue(int kind, std::initializer_list<std::pair<const char*, Any>> values) {
  if (events().blocked.contains(kind)) return;
  auto dict = Dict<Str, Any>::make();
  for (const auto& [name, value] : values) dict.set(Str(name), value);
  events().queue.push_back(Ref<Event>(new Event(kind, dict)));
}
inline std::string control_text(const SDL_Keysym& k) {  // for keys that write no text
  switch (k.sym) {
    case SDLK_KP_ENTER: return "\r";
    case SDLK_KP_PERIOD: return ".";
    case SDLK_KP_PLUS: return "+";
    case SDLK_KP_MINUS: return "-";
    case SDLK_KP_MULTIPLY: return "*";
    case SDLK_KP_DIVIDE: return "/";
    case SDLK_KP_EQUALS: return "=";
    default: break;
  }
  if (k.sym <= 0 || k.sym >= 0x80) return "";
  if ((k.mod & KMOD_CTRL) && k.sym >= SDLK_a && k.sym <= SDLK_z) return std::string(1, static_cast<char>(k.sym - SDLK_a + 1));
  const char ch = (k.mod & KMOD_SHIFT) && k.sym >= SDLK_a && k.sym <= SDLK_z ? static_cast<char>(k.sym - 32) : static_cast<char>(k.sym);
  return std::string(1, ch);
}

inline void take_event(const SDL_Event& e) {
  const Any none = None;
  const auto tuple = [](int x, int y) { return Any(pair(x, y)); };
  switch (e.type) {
    case SDL_KEYDOWN: case SDL_KEYUP: {
      const SDL_Keysym& k = e.key.keysym;
      if (e.type == SDL_KEYDOWN && e.key.repeat && !events().repeat_delay) return;
      std::string unused;
      std::string& text = k.scancode >= 0 && k.scancode < SDL_NUM_SCANCODES ? events().unicode[k.scancode] : unused;
      if (e.type == SDL_KEYDOWN) {
        SDL_Event next;
        SDL_PumpEvents();
        text = SDL_PeepEvents(&next, 1, SDL_PEEKEVENT, SDL_TEXTINPUT, SDL_TEXTINPUT) == 1 && !(k.mod & KMOD_CTRL) && k.sym >= 32 && k.sym != 127
                   ? next.text.text : control_text(k);
      } else if (text.empty()) {
        text = control_text(k);
      }
      enqueue(static_cast<int>(e.type), {{"unicode", Str(text)}, {"key", Int(k.sym)}, {"mod", Int(k.mod)}, {"scancode", Int(static_cast<int>(k.scancode))}, {"window", none}});
      if (e.type == SDL_KEYUP) text.clear();
      break;
    }
    case SDL_TEXTINPUT: enqueue(SDL_TEXTINPUT, {{"text", Str(std::string(e.text.text))}, {"window", none}}); break;
    case SDL_TEXTEDITING:
      enqueue(SDL_TEXTEDITING, {{"text", Str(std::string(e.edit.text))}, {"start", Int(e.edit.start)}, {"length", Int(e.edit.length)}, {"window", none}});
      break;
    case SDL_MOUSEMOTION: {
      const auto button = [&](Uint32 mask) { return Int((e.motion.state & mask) ? 1 : 0); };
      enqueue(SDL_MOUSEMOTION, {{"pos", tuple(e.motion.x, e.motion.y)}, {"rel", tuple(e.motion.xrel, e.motion.yrel)},
                                {"buttons", Any(Tuple<Int, Int, Int>{button(SDL_BUTTON_LMASK), button(SDL_BUTTON_MMASK), button(SDL_BUTTON_RMASK)})},
                                {"touch", e.motion.which == SDL_TOUCH_MOUSEID}, {"window", none}});
      break;
    }
    case SDL_MOUSEBUTTONDOWN: case SDL_MOUSEBUTTONUP:  // 4 and 5 are the wheel in pygame
      enqueue(static_cast<int>(e.type), {{"pos", tuple(e.button.x, e.button.y)}, {"button", Int(e.button.button < 4 ? e.button.button : e.button.button + 2)},
                                         {"touch", e.button.which == SDL_TOUCH_MOUSEID}, {"window", none}});
      break;
    case SDL_MOUSEWHEEL: {
      int x, y;
      SDL_GetMouseState(&x, &y);
      const Cell at = to_picture(x, y);
      for (int i = 0; i < std::abs(e.wheel.y); ++i)
        for (const Uint32 kind : {SDL_MOUSEBUTTONDOWN, SDL_MOUSEBUTTONUP})
          enqueue(static_cast<int>(kind), {{"pos", tuple(at.x, at.y)}, {"button", Int(e.wheel.y > 0 ? 4 : 5)}, {"touch", e.wheel.which == SDL_TOUCH_MOUSEID}, {"window", none}});
      enqueue(SDL_MOUSEWHEEL, {{"flipped", false},  // always, in pygame
                               {"x", Int(e.wheel.x)}, {"y", Int(e.wheel.y)},
                               {"precise_x", static_cast<double>(e.wheel.preciseX)}, {"precise_y", static_cast<double>(e.wheel.preciseY)},
                               {"touch", e.wheel.which == SDL_TOUCH_MOUSEID}, {"window", none}});
      break;
    }
    case SDL_WINDOWEVENT: {
      const int id = e.window.event;
      const auto active = [](int gain, int state) { enqueue(32768, {{"gain", Int(gain)}, {"state", Int(state)}}); };
      if (id == SDL_WINDOWEVENT_EXPOSED) enqueue(32770, {});
      if (id == SDL_WINDOWEVENT_RESIZED)
        enqueue(32769, {{"size", tuple(e.window.data1, e.window.data2)}, {"w", Int(e.window.data1)}, {"h", Int(e.window.data2)}});
      if (id == SDL_WINDOWEVENT_SIZE_CHANGED && window() && !display().renderer && screen() && SDL_GetWindowID(window()) == e.window.windowID)
        screen()->s = SDL_GetWindowSurface(window());
      if (id == SDL_WINDOWEVENT_MINIMIZED) active(0, 4);
      if (id == SDL_WINDOWEVENT_RESTORED) active(1, 4);
      if (id == SDL_WINDOWEVENT_ENTER) active(1, 1);
      if (id == SDL_WINDOWEVENT_LEAVE) active(0, 1);
      if (id == SDL_WINDOWEVENT_FOCUS_GAINED) active(1, 2);
      if (id == SDL_WINDOWEVENT_FOCUS_LOST) active(0, 2);
      if (id < SDL_WINDOWEVENT_SHOWN || id > SDL_WINDOWEVENT_DISPLAY_CHANGED) return;
      if (id == SDL_WINDOWEVENT_MOVED || id == SDL_WINDOWEVENT_RESIZED || id == SDL_WINDOWEVENT_SIZE_CHANGED)
        enqueue(32773 + id, {{"x", Int(e.window.data1)}, {"y", Int(e.window.data2)}, {"window", none}});
      else if (id == SDL_WINDOWEVENT_DISPLAY_CHANGED) enqueue(32773 + id, {{"display_index", Int(e.window.data1)}, {"window", none}});
      else enqueue(32773 + id, {{"window", none}});
      break;
    }
    case SDL_QUIT: enqueue(SDL_QUIT, {}); break;
    case SDL_DROPFILE: case SDL_DROPTEXT:
      enqueue(static_cast<int>(e.type), {{e.type == SDL_DROPFILE ? "file" : "text", Str(e.drop.file)}, {"window", none}});
      SDL_free(e.drop.file);
      break;
    case SDL_DROPBEGIN: case SDL_DROPCOMPLETE: enqueue(static_cast<int>(e.type), {{"window", none}}); break;
    case SDL_AUDIODEVICEADDED: case SDL_AUDIODEVICEREMOVED:
      enqueue(static_cast<int>(e.type), {{"which", Int(e.adevice.which)}, {"iscapture", Int(e.adevice.iscapture)}});
      break;
    default:
      if (events().timer && e.type == events().timer) {
        for (Timer& t : timers()) {
          if (!t.id || t.number != reinterpret_cast<std::uintptr_t>(e.user.data1)) continue;
          if (!events().blocked.contains(t.kind)) events().queue.push_back(Ref<Event>(new Event(t.kind, t.event ? t.event->values.copy() : Dict<Str, Any>::make())));
          if (t.left && --t.left == 0) SDL_RemoveTimer(t.id), t.id = 0;
        }
      } else if (events().posted && e.type >= events().posted + 2) {  // pygame.mixer: the end of a sound or of the music
        enqueue(e.user.code, e.type == events().posted + 2 ? std::initializer_list<std::pair<const char*, Any>>{{"code", Int(static_cast<int>(reinterpret_cast<std::uintptr_t>(e.user.data1)))}}
                                                           : std::initializer_list<std::pair<const char*, Any>>{});
      }
  }
}
inline void own_events() {
  if (events().posted) return;
  events().posted = SDL_RegisterEvents(4);
  events().timer = events().posted + 1;
}
inline void pump() {
  need_video();
  SDL_PumpEvents();
  SDL_Event e;
  while (SDL_PeepEvents(&e, 1, SDL_GETEVENT, SDL_FIRSTEVENT, SDL_LASTEVENT) == 1) take_event(e);
}

// The types an argument names: a number or a sequence of numbers.
inline std::vector<int> event_types(const Any& x) {
  std::vector<int> out;
  int one;
  const auto add = [&](const Any& v) {
    if (!is_int(v) || !any_int(v, one)) throw_type_error("type sequence must contain valid event types");
    if (one < 0 || one >= NUMEVENTS.to_i64()) throw_error<ValueError>("event type out of range");
    out.push_back(one);
  };
  if (is_int(x)) return add(x), out;
  if (!is_sequence(x) && !x.is_str()) throw_type_error("event type must be numeric or a sequence");
  if (x.is_str()) throw_type_error("type sequence must contain valid event types");
  for (std::int64_t i = 0; i < length(x); ++i) add(item(x, i));
  return out;
}
}  // namespace core

inline Str Event::py_repr() {
  return "<Event(" + std::to_string(kind) + "-" + core::event_name(kind) + " " + repr(values).to_std() + ")>";
}
}  // namespace py::pygame

namespace py::pygame_event {
using pygame::Event;
using pygame::core::events;

inline void pump() { pygame::core::pump(); }
inline Str event_name(const Int& type) { return pygame::core::event_name(pygame::core::narrow(type)); }
template <class A = NoneType, class B = NoneType>
List<Ref<Event>> get(const A& eventtype = A(), const Any& pump_first = true, const B& exclude = B()) {
  const Any only(eventtype), without(exclude);
  if (!only.is_none() && !without.is_none()) pygame::core::fail("Invalid combination of excluded and included event type");
  pygame::core::need_video();
  std::vector<int> kinds;
  if (!only.is_none()) kinds = pygame::core::event_types(only);
  if (!without.is_none()) kinds = pygame::core::event_types(without);
  if (bool_(pump_first)) pump();
  auto out = List<Ref<Event>>::make();
  if (only.is_none() && without.is_none()) {
    for (auto& e : events().queue) out.append(std::move(e));
    events().queue.clear();
    return out;
  }
  std::deque<Ref<Event>> rest;
  for (auto& e : events().queue) {
    const bool named = std::find(kinds.begin(), kinds.end(), e->kind) != kinds.end();
    if (named == without.is_none()) out.append(std::move(e));
    else rest.push_back(std::move(e));
  }
  events().queue = std::move(rest);
  return out;
}
template <class A = NoneType>
void clear(const A& eventtype = A(), const Any& pump_first = true) { get(eventtype, pump_first); }
inline Ref<Event> poll() {
  pump();
  if (events().queue.empty()) return Ref<Event>(new Event(0, Dict<Str, Any>::make()));
  auto e = events().queue.front();
  events().queue.pop_front();
  return e;
}
inline Ref<Event> wait(const Int& timeout = 0) {
  pump();
  const Uint64 start = SDL_GetTicks64();
  while (events().queue.empty()) {
    const std::int64_t left = timeout.to_i64() > 0 ? timeout.to_i64() - static_cast<std::int64_t>(SDL_GetTicks64() - start) : 1000;
    if (left <= 0) break;
    {
      const GilRelease free;
      SDL_WaitEventTimeout(nullptr, static_cast<int>(std::min<std::int64_t>(left, 1000)));
    }
    pump();
  }
  return poll();
}
template <class A>
bool peek(const A& eventtype, const Any& pump_first = true) {
  if (bool_(pump_first)) pump();
  const auto kinds = pygame::core::event_types(Any(eventtype));
  return std::any_of(events().queue.begin(), events().queue.end(), [&](const Ref<Event>& e) { return std::find(kinds.begin(), kinds.end(), e->kind) != kinds.end(); });
}
inline Ref<Event> peek() {  // the next event, which stays
  pump();
  return events().queue.empty() ? Ref<Event>(new Event(0, Dict<Str, Any>::make())) : events().queue.front();
}
inline bool post(const Ref<Event>& event) {
  if (!event) throw_type_error("argument must be an Event object");
  pygame::core::need_video();
  if (events().blocked.contains(event->kind)) return false;
  events().queue.push_back(event);
  SDL_Event wake{};
  wake.type = events().posted;
  SDL_PushEvent(&wake);
  return true;
}
inline Int custom_type() {
  if (events().next_custom >= pygame::NUMEVENTS.to_i64()) pygame::core::fail("pygame.event.custom_type made too many event types.");
  return Int(events().next_custom++);
}
template <class A>
void set_blocked(const A& type) {
  pygame::core::need_video();
  const Any x(type);
  if (x.is_none()) {
    for (int i = 0; i < pygame::NUMEVENTS.to_i64(); ++i) events().blocked.insert(i);
    return;
  }
  for (int kind : pygame::core::event_types(x)) events().blocked.insert(kind);
}
template <class A>
void set_allowed(const A& type) {
  pygame::core::need_video();
  const Any x(type);
  if (x.is_none()) return events().blocked.clear();
  for (int kind : pygame::core::event_types(x)) events().blocked.erase(kind);
}
template <class A>
bool get_blocked(const A& type) {
  pygame::core::need_video();
  const auto kinds = pygame::core::event_types(Any(type));
  return std::any_of(kinds.begin(), kinds.end(), [](int kind) { return events().blocked.contains(kind); });
}
inline void set_grab(const Any& on) {
  pygame::core::need_window();
  SDL_SetWindowGrab(pygame::core::window(), bool_(on) ? SDL_TRUE : SDL_FALSE);
}
inline bool get_grab() {
  pygame::core::need_video();
  return pygame::core::window() && SDL_GetWindowGrab(pygame::core::window());
}
}  // namespace py::pygame_event

// ---- The keyboard --------------------------------------------------------------------------
namespace py::pygame {
class ScancodeWrapper final : public core::Base {  // what key.get_pressed() gives
 public:
  Uint8 down[SDL_NUM_SCANCODES];
  bool __getitem__(const Int& key) const {
    if (key.to_i64() < INT_MIN || key.to_i64() > INT_MAX) throw_error<IndexError>("tuple index out of range");
    return down[SDL_GetScancodeFromKey(core::narrow(key))] != 0;
  }
  Int py_len() override { return Int(static_cast<int>(SDL_NUM_SCANCODES)); }
  Any py_getitem(const Any& key) override { return __getitem__(to_index(key)); }
  struct Cursor {
    using value_type = bool;
    Ref<ScancodeWrapper> keys;
    int at = 0;
    bool step(bool& out) { return at < SDL_NUM_SCANCODES && (out = keys->down[at++] != 0, true); }
  };
  Cursor py_cursor() { return {Ref<ScancodeWrapper>(this)}; }
  Str py_repr() override {
    std::string out = "pygame.key.ScancodeWrapper(";
    for (int i = 0; i < SDL_NUM_SCANCODES; ++i) out += (i ? ", " : "") + std::string(down[i] ? "True" : "False");
    return out + ")";
  }

 private:
  std::string_view shown_type() const override { return "pygame.key.ScancodeWrapper"; }
  std::string_view names() const override { return " __getitem__ __len__ "; }
};
}  // namespace py::pygame
namespace py {
template <IntLike I> bool index(const Ref<pygame::ScancodeWrapper>& keys, const I& key) { return keys->__getitem__(key); }
}  // namespace py

namespace py::pygame_key {
using pygame::ScancodeWrapper;
using pygame::core::need_video;
inline Ref<ScancodeWrapper> get_pressed() {
  need_video();
  auto keys = Ref<ScancodeWrapper>(new ScancodeWrapper);
  std::memcpy(keys->down, SDL_GetKeyboardState(nullptr), sizeof keys->down);
  return keys;
}
inline Int get_mods() { return need_video(), Int(static_cast<int>(SDL_GetModState())); }
inline void set_mods(const Int& mods) { need_video(), SDL_SetModState(static_cast<SDL_Keymod>(mods.to_i64())); }
inline bool get_focused() { return need_video(), SDL_GetKeyboardFocus() != nullptr; }
inline Str name(const Int& key, const Any& use_compat = true) {
  if (!bool_(use_compat)) return SDL_GetKeyName(pygame::core::narrow(key));
  const auto* end = std::end(pygame::core::kKeyNames);
  const int code = pygame::core::narrow(key);
  const auto* found = std::lower_bound(std::begin(pygame::core::kKeyNames), end, code, [](const pygame::core::Named& a, int k) { return a.code < k; });
  return found != end && found->code == code ? found->name : "";
}
inline Int key_code(const Str& name) {
  need_video();
  for (const auto& known : pygame::core::kKeyNames)
    if (name == known.name) return Int(known.code);
  const SDL_Keycode code = SDL_GetKeyFromName(name.to_std().c_str());
  if (code == SDLK_UNKNOWN) throw_error<ValueError>("unknown key name");
  return Int(code);
}
inline void set_repeat() { need_video(), pygame::core::events().repeat_delay = pygame::core::events().repeat_interval = 0; }
inline void set_repeat(const Int& delay, const Int& interval = 0) {
  need_video();
  if (delay < 0 || interval < 0) throw_error<ValueError>("delay and interval must equal at least 0");
  pygame::core::events().repeat_delay = pygame::core::narrow(delay);
  pygame::core::events().repeat_interval = interval ? pygame::core::narrow(interval) : pygame::core::narrow(delay);
}
inline Tuple<Int, Int> get_repeat() { return need_video(), pygame::core::pair(pygame::core::events().repeat_delay, pygame::core::events().repeat_interval); }
inline void start_text_input() { SDL_StartTextInput(); }
inline void stop_text_input() { SDL_StopTextInput(); }
template <class R>
void set_text_input_rect(const R& rect) {
  SDL_Rect r;
  if (is_none(rect)) return;
  if (!pygame::core::read_rect(rect, r)) throw_type_error("Invalid rect argument");
  SDL_SetTextInputRect(&r);
}
}  // namespace py::pygame_key

// ---- The mouse -----------------------------------------------------------------------------
namespace py::pygame_mouse {
using pygame::core::need_video;
inline Tuple<Int, Int> get_pos() {
  need_video();
  int x, y;
  SDL_GetMouseState(&x, &y);
  const auto at = pygame::core::to_picture(x, y);
  return pygame::core::pair(at.x, at.y);
}
inline Tuple<Int, Int> get_rel() {
  need_video();
  int x, y;
  SDL_GetRelativeMouseState(&x, &y);
  return pygame::core::pair(x, y);
}
inline Tuple<bool, bool, bool> get_pressed() {
  need_video();
  const Uint32 s = SDL_GetMouseState(nullptr, nullptr);
  return {(s & SDL_BUTTON_LMASK) != 0, (s & SDL_BUTTON_MMASK) != 0, (s & SDL_BUTTON_RMASK) != 0};
}
inline VTuple<bool> get_pressed(const Int& num_buttons) {
  need_video();
  if (num_buttons != 3 && num_buttons != 5) throw_error<ValueError>("Number of buttons needs to be 3 or 5.");
  const Uint32 s = SDL_GetMouseState(nullptr, nullptr);
  auto all = List<bool>::make();
  for (int i = 1; i <= pygame::core::narrow(num_buttons); ++i) all.append((s & SDL_BUTTON(i)) != 0);
  return VTuple<bool>::make(all);
}
template <class A, class B = NoneType>
void set_pos(const A& x, const B& y = B()) {
  pygame::core::need_window();
  pygame::core::Cell c;
  if (!pygame::core::read_cells(x, y, c)) throw_type_error("invalid position argument for set_pos");
  c = pygame::core::to_window(c.x, c.y);
  SDL_WarpMouseInWindow(pygame::core::window(), static_cast<Uint16>(c.x), static_cast<Uint16>(c.y));
}
inline bool get_visible() { return need_video(), SDL_ShowCursor(SDL_QUERY) == SDL_ENABLE; }
inline bool set_visible(const Any& on) {
  need_video();
  const bool before = SDL_ShowCursor(SDL_QUERY) == SDL_ENABLE, wanted = bool_(on);
  SDL_ShowCursor(wanted ? SDL_ENABLE : SDL_DISABLE);
  if (pygame::core::window()) SDL_SetRelativeMouseMode(!wanted && SDL_GetWindowGrab(pygame::core::window()) ? SDL_TRUE : SDL_FALSE);
  return before;
}
inline bool get_focused() { return need_video(), SDL_GetMouseFocus() != nullptr; }
inline void set_cursor(const Int& system) {
  need_video();
  static SDL_Cursor* now = nullptr;
  SDL_Cursor* made = SDL_CreateSystemCursor(static_cast<SDL_SystemCursor>(system.to_i64()));
  if (!made) pygame::core::fail_sdl();
  SDL_SetCursor(made);
  if (now) SDL_FreeCursor(now);
  now = made;
}
}  // namespace py::pygame_mouse

// ---- The window ----------------------------------------------------------------------------
namespace py::pygame {
class VidInfo final : public core::Base {  // pygame.display.Info()
 public:
  Int current_w, current_h, bitsize, bytesize;
  VidInfo() {
    SDL_DisplayMode mode{};
    SDL_GetCurrentDisplayMode(0, &mode);
    const SDL_Surface* s = core::screen() ? core::screen()->s : nullptr;
    current_w = Int(s ? s->w : mode.w), current_h = Int(s ? s->h : mode.h);
    bitsize = Int(s ? int(s->format->BitsPerPixel) : 32), bytesize = Int(s ? int(s->format->BytesPerPixel) : 4);
  }

  Str py_repr() override {
    const SDL_PixelFormat& f = format();
    char out[640];
    std::snprintf(out, sizeof out,
                  "<VideoInfo(hw = 0, wm = 1,video_mem = 0\n"
                  "         blit_hw = 0, blit_hw_CC = 0, blit_hw_A = 0,\n"
                  "         blit_sw = 0, blit_sw_CC = 0, blit_sw_A = 0,\n"
                  "         bitsize  = %d, bytesize = %d,\n"
                  "         masks =  (0x%08x, 0x%08x, 0x%08x, 0x%08x),\n"
                  "         shifts = (%d, %d, %d, %d),\n"
                  "         losses =  (%d, %d, %d, %d),\n"
                  "         current_w = %d, current_h = %d\n"
                  "         pixel_format = %s)\n>",
                  f.BitsPerPixel, f.BytesPerPixel, f.Rmask, f.Gmask, f.Bmask, f.Amask, f.Rshift, f.Gshift, f.Bshift, f.Ashift, f.Rloss, f.Gloss, f.Bloss,
                  f.Aloss, core::narrow(current_w), core::narrow(current_h), SDL_GetPixelFormatName(f.format));
    return out;
  }

 private:
  std::string_view shown_type() const override { return "pygame.display.VidInfo"; }
  std::string_view names() const override { return " "; }
  static const SDL_PixelFormat& format() {
    static const SDL_PixelFormat* usual = SDL_AllocFormat(SDL_PIXELFORMAT_RGB888);
    return core::screen() && core::screen()->s ? *core::screen()->s->format : *usual;
  }
  bool read(std::string_view name, Any& out) override {
    const SDL_PixelFormat& f = format();
    const auto four = [](auto a, auto b, auto c, auto d) { return Tuple<Int, Int, Int, Int>(Int(std::int64_t{a}), Int(std::int64_t{b}), Int(std::int64_t{c}), Int(std::int64_t{d})); };
    if (name == "current_w") return out = current_w, true;
    if (name == "current_h") return out = current_h, true;
    if (name == "bitsize") return out = bitsize, true;
    if (name == "bytesize") return out = bytesize, true;
    if (name == "masks") return out = four(f.Rmask, f.Gmask, f.Bmask, f.Amask), true;
    if (name == "shifts") return out = four(f.Rshift, f.Gshift, f.Bshift, f.Ashift), true;
    if (name == "losses") return out = four(f.Rloss, f.Gloss, f.Bloss, f.Aloss), true;
    if (name == "wm") return out = Int(1), true;
    if (name == "hw" || name == "video_mem" || name.starts_with("blit_")) return out = Int(0), true;
    return false;
  }
};
}  // namespace py::pygame

namespace py::pygame_display {
using pygame::Rect;
using pygame::Surface;
using pygame::VidInfo;
using pygame::core::display;
using pygame::core::need_video;
using pygame::core::need_window;
using pygame::core::screen;
using pygame::core::window;

inline void quit();
inline void init() {
  if (pygame::core::video_on()) return;
  SDL_SetMainReady();
  SDL_SetHint(SDL_HINT_NO_SIGNAL_HANDLERS, "1");  // Ctrl+C ends the program
  if (SDL_InitSubSystem(SDL_INIT_VIDEO | SDL_INIT_TIMER) < 0) pygame::core::fail_sdl();
  static const int once = std::atexit([] { SDL_Quit(); });
  static_cast<void>(once);
  pygame::core::own_events();
  SDL_StartTextInput();
}
inline void quit() {
  pygame::core::drop_window();
  pygame::core::events().queue.clear();
  display().icon = Ref<Surface>(None);
  if (pygame::core::video_on()) SDL_QuitSubSystem(SDL_INIT_VIDEO);
}
inline bool get_init() { return pygame::core::video_on(); }

template <class S = NoneType>
Ref<Surface> set_mode(const S& size = S(), const Int& flags = 0, const Int& depth = 0, const Int& screen_number = 0, const Int& vsync = 0) {
  static_cast<void>(depth);
  init();
  pygame::core::Cell c;
  if (!is_none(size) && !pygame::core::read_cell(size, c)) throw_type_error("size must be two numbers");
  if (c.x < 0 || c.y < 0) pygame::core::fail("Cannot set negative sized display mode");
  const Uint32 wanted = static_cast<Uint32>(flags.to_i64());
  const auto has = [&](const Int& flag) { return (wanted & static_cast<Uint32>(flag.to_i64())) != 0; };
  if (has(pygame::OPENGL)) pygame::core::fail("OpenGL windows are not supported by PyToCPP");
  const int number = pygame::core::narrow(screen_number);
  const bool scaled = has(pygame::SCALED), full = has(pygame::FULLSCREEN);
  SDL_DisplayMode desktop{};
  if (SDL_GetDesktopDisplayMode(number, &desktop) != 0) throw_error<ValueError>("The display index must be between 0 and the number of displays.");
  if (!c.x || !c.y) {
    if (scaled) pygame::core::fail("Cannot set 0 sized SCALED display mode");
    if (!c.x) c.x = desktop.w;
    if (!c.y) c.y = desktop.h;
  }
  auto& d = display();
  Uint32 kind = 0;
  if (full) kind |= scaled || (c.x == desktop.w && c.y == desktop.h) ? SDL_WINDOW_FULLSCREEN_DESKTOP : SDL_WINDOW_FULLSCREEN;
  if (has(pygame::RESIZABLE)) kind |= SDL_WINDOW_RESIZABLE;
  if (has(pygame::NOFRAME)) kind |= SDL_WINDOW_BORDERLESS;
  if (has(pygame::HIDDEN)) kind |= SDL_WINDOW_HIDDEN;
  int w = c.x, h = c.y;
  if (scaled && !full) {  // the largest whole factor that fits the desktop
    const int factor = std::max(1, std::min(desktop.w * 8 / 10 / c.x, desktop.h * 8 / 10 / c.y));
    w *= factor, h *= factor;
  }
  Ref<Surface> old = screen();
  if (window() && (d.flags != wanted || scaled)) {
    if (old) old->s = nullptr;
    screen() = Ref<Surface>(None);
    pygame::core::drop_window();
  }
  if (window()) {
    SDL_SetWindowSize(window(), w, h);
  } else {
    int x = static_cast<int>(SDL_WINDOWPOS_UNDEFINED_DISPLAY(number)), y = x;
    if (const char* at = std::getenv("SDL_VIDEO_WINDOW_POS")) std::sscanf(at, "%d,%d", &x, &y);
    if (const char* centered = std::getenv("SDL_VIDEO_CENTERED"); centered && *centered && *centered != '0')
      x = y = static_cast<int>(SDL_WINDOWPOS_CENTERED_DISPLAY(number));
    window() = SDL_CreateWindow(d.title.c_str(), x, y, w, h, kind);
    if (!window()) pygame::core::fail_sdl();
    if (d.icon) SDL_SetWindowIcon(window(), d.icon->get());
  }
  d.flags = wanted;
  SDL_Surface* made;
  if (scaled) {
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "nearest");
    d.renderer = SDL_CreateRenderer(window(), -1, vsync.to_i64() ? SDL_RENDERER_PRESENTVSYNC : 0);
    if (!d.renderer) d.renderer = SDL_CreateRenderer(window(), -1, SDL_RENDERER_SOFTWARE);
    if (!d.renderer) pygame::core::fail("failed to create renderer");
    SDL_RenderSetIntegerScale(d.renderer, full ? SDL_FALSE : SDL_TRUE);
    SDL_RenderSetLogicalSize(d.renderer, c.x, c.y);
    d.texture = SDL_CreateTexture(d.renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, c.x, c.y);
    made = SDL_CreateRGBSurface(SDL_SWSURFACE, c.x, c.y, 32, 0xff0000, 0xff00, 0xff, 0);
    if (made) SDL_SetSurfaceBlendMode(made, SDL_BLENDMODE_NONE);
  } else {
    made = SDL_GetWindowSurface(window());
  }
  if (!made) pygame::core::fail_sdl();
  if (!old) old = Ref<Surface>(new Surface(static_cast<SDL_Surface*>(nullptr), false));
  old->s = made, old->owned = scaled;
  screen() = old;
  SDL_FillRect(made, nullptr, SDL_MapRGB(made->format, 0, 0, 0));
  SDL_PumpEvents();
  return old;
}
inline Ref<Surface> get_surface() { return pygame::core::video_on() ? screen() : Ref<Surface>(None); }

inline void flip() {
  need_window();
  auto& d = display();
  int bad;
  {
    const GilRelease free;
    if (d.renderer) {
      bad = SDL_UpdateTexture(d.texture, nullptr, screen()->s->pixels, screen()->s->pitch);
      SDL_RenderClear(d.renderer);
      SDL_RenderCopy(d.renderer, d.texture, nullptr, nullptr);
      SDL_RenderPresent(d.renderer);
    } else {
      bad = SDL_UpdateWindowSurface(window());
    }
  }
  if (bad < 0) pygame::core::fail_sdl();
}
template <class A = NoneType, class B = NoneType, class C = NoneType, class D = NoneType>
void update(const A& a = A(), const B& b = B(), const C& c = C(), const D& e = D()) {
  need_window();
  if (display().renderer || is_none(a)) return flip();
  std::vector<SDL_Rect> all;
  SDL_Rect r;
  const auto add = [&] {
    const SDL_Rect whole{0, 0, screen()->get()->w, screen()->get()->h};
    if (SDL_IntersectRect(&r, &whole, &r)) all.push_back(r);
  };
  const Any first(a);
  if (!is_none(b)) {
    r = pygame::core::rect_from(a, b, c, e, "invalid rectstyle argument"), add();
  } else if (pygame::core::read_rect(first, r)) {
    add();
  } else {
    if (!first.object()) throw_error<ValueError>("update_rects requires a single list of rects");
    for (const Any& one : first) {
      if (one.is_none()) continue;
      if (!pygame::core::read_rect(one, r)) throw_error<ValueError>("update_rects requires a single list of rects");
      add();
    }
  }
  if (!all.empty() && SDL_UpdateWindowSurfaceRects(window(), all.data(), static_cast<int>(all.size())) < 0) pygame::core::fail_sdl();
}
inline void set_caption(const Str& title, const Any& icontitle = None) {
  static_cast<void>(icontitle);
  display().title = title.to_std();
  if (window()) SDL_SetWindowTitle(window(), display().title.c_str());
}
inline VTuple<Str> get_caption() {
  auto both = List<Str>::make();
  if (window()) both.append(Str(display().title)), both.append(Str(display().title));
  return VTuple<Str>::make(both);
}
inline void set_icon(const Ref<Surface>& icon) {
  if (!icon) throw_type_error("argument 1 must be pygame.surface.Surface, not None");
  init();
  display().icon = icon->copy();  // the icon may be the window's own surface
  if (window()) SDL_SetWindowIcon(window(), icon->get());
}
inline Tuple<Int, Int> get_window_size() {
  need_window();
  int w, h;
  SDL_GetWindowSize(window(), &w, &h);
  return pygame::core::pair(w, h);
}
inline Str get_driver() { return need_video(), SDL_GetCurrentVideoDriver(); }
inline bool get_active() { return need_window(), !(SDL_GetWindowFlags(window()) & (SDL_WINDOW_MINIMIZED | SDL_WINDOW_HIDDEN)); }
inline bool iconify() { return need_window(), SDL_MinimizeWindow(window()), true; }
inline bool is_fullscreen() { return need_window(), (SDL_GetWindowFlags(window()) & SDL_WINDOW_FULLSCREEN) != 0; }
inline Int toggle_fullscreen() {
  need_window();
  const bool full = is_fullscreen();
  if (SDL_SetWindowFullscreen(window(), full ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP) < 0) return Int(0);
  if (!display().renderer) screen()->s = SDL_GetWindowSurface(window());
  return Int(1);
}
inline Int get_num_displays() { return need_video(), Int(SDL_GetNumVideoDisplays()); }
inline List<Tuple<Int, Int>> get_desktop_sizes() {
  need_video();
  auto all = List<Tuple<Int, Int>>::make();
  for (int i = 0; i < SDL_GetNumVideoDisplays(); ++i) {
    SDL_DisplayMode m;
    if (SDL_GetDesktopDisplayMode(i, &m) < 0) pygame::core::fail_sdl();
    all.append(pygame::core::pair(m.w, m.h));
  }
  return all;
}
inline List<Tuple<Int, Int>> list_modes(const Int& = 0, const Int& = 0, const Int& number = 0) {
  need_video();
  auto all = List<Tuple<Int, Int>>::make();
  for (int i = 0; i < SDL_GetNumDisplayModes(pygame::core::narrow(number)); ++i) {
    SDL_DisplayMode m;
    if (SDL_GetDisplayMode(pygame::core::narrow(number), i, &m) < 0) pygame::core::fail_sdl();
    const auto size = pygame::core::pair(m.w, m.h);
    if (len(all) == 0 || !(index(all, -1) == size)) all.append(size);
  }
  return all;
}
template <class S>
Int mode_ok(const S& size, const Int& = 0, const Int& = 0, const Int& number = 0) {  // bits of a colour, 0 when the size is too large
  need_video();
  pygame::core::Cell c;
  if (!pygame::core::read_cell(size, c)) throw_type_error("size must be two numbers");
  SDL_DisplayMode wanted{}, found{};
  wanted.w = c.x, wanted.h = c.y;
  return Int(SDL_GetClosestDisplayMode(pygame::core::narrow(number), &wanted, &found) ? static_cast<int>(SDL_BITSPERPIXEL(found.format)) : 0);
}
inline Ref<VidInfo> Info() { return need_video(), Ref<VidInfo>(new VidInfo); }
}  // namespace py::pygame_display

// ---- Time ----------------------------------------------------------------------------------
namespace py::pygame {
class Clock final : public core::Base {
 public:
  Clock() { SDL_InitSubSystem(SDL_INIT_TIMER), last_ = SDL_GetTicks64(); }
  template <class F = Int>
  Int tick(const F& framerate = F()) { return next(framerate, false); }
  template <class F = Int>
  Int tick_busy_loop(const F& framerate = F()) { return next(framerate, true); }
  Int get_time() const { return Int(passed_); }
  Int get_rawtime() const { return Int(raw_); }
  double get_fps() const { return fps_; }

  Str py_repr() override {
    char text[60];
    std::snprintf(text, sizeof text, "<Clock(fps=%.2f)>", fps_);
    return text;
  }
  Any py_call_method(std::string_view name, const Args& args) override {
    using A = const BoundArgs&;
    if (name == "tick") return core::with_args(name, args, 0, {"framerate"}, [&](A a) { return tick(a.has(0) ? a[0] : Any(0)); });
    if (name == "tick_busy_loop") return core::with_args(name, args, 0, {"framerate"}, [&](A a) { return tick_busy_loop(a.has(0) ? a[0] : Any(0)); });
    if (name == "get_time") return core::with_args(name, args, 0, {}, [&](A) { return get_time(); });
    if (name == "get_rawtime") return core::with_args(name, args, 0, {}, [&](A) { return get_rawtime(); });
    if (name == "get_fps") return core::with_args(name, args, 0, {}, [&](A) { return get_fps(); });
    return Base::py_call_method(name, args);
  }

 private:
  Uint64 last_ = 0, fps_start_ = 0;
  std::int64_t passed_ = 0, raw_ = 0;
  int count_ = 0;
  double fps_ = 0;

  template <class F>
  Int next(const F& framerate, bool busy) {
    double rate;
    if (!core::read_float(framerate, rate)) throw_type_error("must be real number, not " + type_name(framerate).to_std());
    if (rate != 0) {
      raw_ = static_cast<std::int64_t>(SDL_GetTicks64() - last_);
      const std::int64_t wait = static_cast<std::int64_t>(1000.0 / rate) - raw_;
      if (wait > 0) {
        const GilRelease free;
        if (busy) {
          const Uint64 end = SDL_GetTicks64() + static_cast<Uint64>(wait);
          if (wait > 10) SDL_Delay(static_cast<Uint32>(wait - 10));
          while (SDL_GetTicks64() < end) {}
        } else {
          SDL_Delay(static_cast<Uint32>(wait));
        }
      }
    }
    const Uint64 now = SDL_GetTicks64();
    passed_ = static_cast<std::int64_t>(now - last_), last_ = now;
    if (rate == 0) raw_ = passed_;
    if (!fps_start_) {
      count_ = 0, fps_start_ = now;
    } else if (++count_ >= 10) {
      fps_ = now > fps_start_ ? count_ / (static_cast<double>(now - fps_start_) / 1000.0) : 0;
      count_ = 0, fps_start_ = now;
    }
    return Int(passed_);
  }
  std::string_view shown_type() const override { return "pygame.time.Clock"; }
  std::string_view names() const override { return " tick tick_busy_loop get_time get_rawtime get_fps "; }
};
}  // namespace py::pygame

namespace py::pygame_time {
using pygame::Clock;
inline Int get_ticks() { return SDL_WasInit(SDL_INIT_TIMER) ? Int(static_cast<std::int64_t>(SDL_GetTicks64())) : Int(0); }
inline Int wait(const Int& milliseconds) {
  if (!SDL_WasInit(SDL_INIT_TIMER)) SDL_InitSubSystem(SDL_INIT_TIMER);
  const Uint64 start = SDL_GetTicks64();
  if (milliseconds > 0) {
    const GilRelease free;
    SDL_Delay(static_cast<Uint32>(milliseconds.to_i64()));
  }
  return Int(static_cast<std::int64_t>(SDL_GetTicks64() - start));
}
inline Int delay(const Int& milliseconds) { return wait(milliseconds); }
template <class E>
void set_timer(const E& event, const Int& millis, const Int& loops = 0) {
  using namespace pygame::core;
  need_video();
  const Any x(event);
  Timer t;
  if (const auto* e = as<pygame::Event>(x)) t.event = cast<Ref<pygame::Event>>(x), t.kind = e->kind;
  else if (!is_int(x) || !any_int(x, t.kind)) throw_type_error("first argument must be an event type or event object");
  auto& all = timers();
  std::erase_if(all, [&](const Timer& old) {
    if (old.kind != t.kind) return false;
    if (old.id) SDL_RemoveTimer(old.id);
    return true;
  });
  if (millis <= 0) return;
  t.left = narrow(loops);
  static std::uintptr_t number = 0;
  ++number;
  // The callback runs in a thread of SDL: it only sends an SDL event.
  const auto ring = [](Uint32 interval, void* which) -> Uint32 {
    SDL_Event e{};
    e.type = events().timer;
    e.user.data1 = which;
    SDL_PushEvent(&e);
    return interval;
  };
  t.id = SDL_AddTimer(static_cast<Uint32>(millis.to_i64()), ring, reinterpret_cast<void*>(number));
  if (!t.id) fail_sdl();
  t.number = number;
  all.push_back(std::move(t));
}
}  // namespace py::pygame_time
