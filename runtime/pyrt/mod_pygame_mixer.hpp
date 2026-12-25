// pygame.mixer and pygame.mixer.music: sounds, with SDL2_mixer.
//
// SDL_mixer calls back in its own thread when a sound ends.  That function touches no
// Python object: it starts the next sound by its address and sends an SDL event.  What the
// channels hold for Python is put right the next time the program looks at a channel.
#pragma once

#if __has_include(<SDL2/SDL_mixer.h>)
#include <SDL2/SDL_mixer.h>
#else
#include <SDL_mixer.h>
#endif

#include <atomic>
#include <mutex>

#include "mod_pygame_display.hpp"
#include "mod_pygame_image.hpp"

namespace py::pygame {
class Sound;
class Channel;

namespace core {
struct Voice {              // a channel
  Mix_Chunk *playing = nullptr, *next = nullptr;  // for the audio thread, with voices_lock()
  int event = 0;
  Ref<Sound> sound, queued;  // for the program
};
inline std::vector<Voice>& voices() {
  static auto* all = new std::vector<Voice>;
  return *all;
}
inline std::mutex& voices_lock() {
  static auto* lock = new std::mutex;
  return *lock;
}
inline void need_mixer() { if (!SDL_WasInit(SDL_INIT_AUDIO)) fail("mixer not initialized"); }
inline int group_of(const Mix_Chunk* chunk) { return static_cast<int>(reinterpret_cast<std::intptr_t>(chunk) >> 4 & 0x7fffffff); }
inline void send_end(int event, int code, int kind) {
  if (!event || !SDL_WasInit(SDL_INIT_VIDEO) || !events().posted) return;
  SDL_Event e{};
  e.type = events().posted + static_cast<Uint32>(kind);  // 2: of a channel, 3: of the music
  e.user.code = event;
  e.user.data1 = reinterpret_cast<void*>(static_cast<std::intptr_t>(code));
  SDL_PushEvent(&e);
}
inline void channel_ended(int channel) {
  Mix_Chunk* next = nullptr;
  int event = 0;
  {
    const std::lock_guard hold(voices_lock());
    if (static_cast<std::size_t>(channel) >= voices().size()) return;
    Voice& v = voices()[static_cast<std::size_t>(channel)];
    event = v.event, next = v.next;
    v.playing = next, v.next = nullptr;
  }
  send_end(event, channel, 2);
  if (next && Mix_PlayChannelTimed(channel, next, 0, -1) != -1) Mix_GroupChannel(channel, group_of(next));
  else if (!next) Mix_GroupChannel(channel, -1);  // the sound no longer counts it
}

struct MusicFile {
  Mix_Music* music = nullptr;
  std::string data;  // of a file object
};
struct Player {
  std::mutex lock;
  MusicFile now, next;
  std::vector<MusicFile> old;  // ended in the audio thread, freed by the program
  int next_loops = 0, event = 0;
  std::atomic<std::int64_t> heard{0};                 // bytes since play()
  std::atomic<std::int64_t> since{-1};                // ticks at the last piece of music, -1: not playing
  int wanted_rate = 0, wanted_format = 0, wanted_channels = 0, wanted_buffer = 0;  // pre_init()
};
inline Player& player() {
  static auto* p = new Player;
  return *p;
}
inline void music_heard(void*, Uint8*, int size) {
  if (Mix_PausedMusic()) return;
  player().heard += size;
  player().since = static_cast<std::int64_t>(SDL_GetTicks64());
}
inline void music_ended() {
  Player& p = player();
  send_end(p.event, 0, 3);
  Mix_Music* next = nullptr;
  int loops = 0;
  {
    const std::lock_guard hold(p.lock);
    if (p.next.music) {
      p.old.push_back(std::move(p.now));
      p.now = std::move(p.next), p.next = {};
      next = p.now.music, loops = p.next_loops;
    }
  }
  p.heard = 0;
  if (next) {
    p.since = static_cast<std::int64_t>(SDL_GetTicks64());
    Mix_PlayMusic(next, loops);
  } else {
    p.since = -1;
    Mix_SetPostMix(nullptr, nullptr);
  }
}
inline void drop(MusicFile& file) {
  if (file.music) Mix_FreeMusic(file.music);
  file = {};
}
// Taken away while nobody plays it.
inline MusicFile take(MusicFile& file) {
  const std::lock_guard hold(player().lock);
  return std::exchange(file, {});
}
inline void clear_old() {
  std::vector<MusicFile> old;
  {
    const std::lock_guard hold(player().lock);
    old.swap(player().old);
  }
  for (auto& file : old) drop(file);
}
inline std::int64_t frame_size() {
  int rate = 0, channels = 0;
  Uint16 format = 0;
  Mix_QuerySpec(&rate, &format, &channels);
  return std::max<std::int64_t>(1, std::int64_t{channels} * (format & 0xff) / 8);
}
inline double volume_of(int volume) { return volume / 128.0; }
template <class V>
int read_volume(const V& value) {
  double d;
  if (!read_float(value, d)) throw_type_error("must be real number, not " + type_name(value).to_std());
  return cut(d * 128);
}
}  // namespace core

class Sound final : public core::Base {
 public:
  template <class F, class B = NoneType>
  explicit Sound(const F& file, const B& buffer = B()) {
    core::need_mixer();
    const Any x(file), bytes(buffer);
    std::string name;
    if (!bytes.is_none()) {
      if (bytes.is_str()) throw_type_error("Unicode object not allowed as buffer object");
      if (!from_buffer(bytes)) throw_type_error("Expected object with buffer interface: got a " + type_name_std(bytes));
    } else if (core::read_path(x, name)) {
      load(core::open_path(name));
    } else if (x.object() && x.hasattr("read")) {
      const std::string data = core::read_file(x);
      load(SDL_RWFromConstMem(data.data(), static_cast<int>(data.size())));
    } else if (!from_buffer(x)) {
      throw_type_error("Unrecognized argument (type " + type_name_std(x) + ")");
    }
  }
  Sound(const Sound&) = delete;
  Sound& operator=(const Sound&) = delete;
  ~Sound() override { if (chunk) Mix_FreeChunk(chunk); }

  Mix_Chunk* chunk = nullptr;

  Ref<Channel> play(const Int& loops = 0, const Int& maxtime = 0, const Int& fade_ms = 0);
  void stop() { core::need_mixer(), Mix_HaltGroup(core::group_of(chunk)); }
  void fadeout(const Int& time) { core::need_mixer(), Mix_FadeOutGroup(core::group_of(chunk), core::narrow(time)); }
  template <class V>
  void set_volume(const V& value) { core::need_mixer(), Mix_VolumeChunk(chunk, core::read_volume(value)); }
  double get_volume() const { return core::need_mixer(), core::volume_of(Mix_VolumeChunk(chunk, -1)); }
  Int get_num_channels() const { return core::need_mixer(), Int(Mix_GroupCount(core::group_of(chunk))); }
  double get_length() const {
    core::need_mixer();
    int rate = 0, channels = 0;
    Uint16 format = 0;
    Mix_QuerySpec(&rate, &format, &channels);
    return static_cast<float>(chunk->alen / static_cast<Uint32>(core::frame_size())) / static_cast<float>(rate);
  }
  Bytes get_raw() const { return core::need_mixer(), Bytes(std::string(reinterpret_cast<const char*>(chunk->abuf), chunk->alen)); }

  Any py_call_method(std::string_view name, const Args& args) override;

 private:
  std::string data_;  // the sound itself, if it came from bytes

  void load(SDL_RWops* from) {
    if (!from) core::fail_sdl();
    {
      const GilRelease free;
      chunk = Mix_LoadWAV_RW(from, 1);
    }
    if (!chunk) core::fail(Mix_GetError());
  }
  bool from_buffer(const Any& x) {
    if (const auto* b = core::as<BytesObj>(x)) data_ = std::string(b->view());
    else if (x.object() && x.hasattr("tobytes")) data_ = std::string(cast<Bytes>(x.call_method("tobytes")).view());
    else if (x.object() && type_name_std(x) == "bytearray") data_ = std::string(cast<Bytes>(x.call_method("copy").call_method("__bytes__")).view());
    else return false;
    chunk = Mix_QuickLoad_RAW(reinterpret_cast<Uint8*>(data_.data()), static_cast<Uint32>(data_.size()));
    if (!chunk) core::fail(Mix_GetError());
    return true;
  }
  std::string_view shown_type() const override { return "pygame.mixer.Sound"; }
  std::string_view names() const override { return " play stop fadeout set_volume get_volume get_num_channels get_length get_raw "; }
};

class Channel final : public core::Base {
 public:
  explicit Channel(const Int& id) : number(core::narrow(id)) {
    core::need_mixer();
    if (number < 0 || number >= Mix_AllocateChannels(-1)) throw_error<IndexError>("invalid channel index");
  }
  int number;

  void play(const Ref<Sound>& sound, const Int& loops = 0, const Int& maxtime = 0, const Int& fade_ms = 0) {
    core::need_mixer();
    if (!sound) throw_type_error("argument 1 must be pygame.mixer.Sound, not None");
    start(number, sound, loops, maxtime, fade_ms);
  }
  // On this channel, or on any free one (-1).  The number of the channel, or -1.
  static int start(int which, const Ref<Sound>& sound, const Int& loops, const Int& maxtime, const Int& fade_ms) {
    const int again = core::narrow(loops), limit = maxtime > 0 ? core::narrow(maxtime) : -1, fade = core::narrow(fade_ms);
    const int got = fade > 0 ? Mix_FadeInChannelTimed(which, sound->chunk, again, fade, limit) : Mix_PlayChannelTimed(which, sound->chunk, again, limit);
    if (got == -1) return -1;
    Mix_Volume(got, 128);
    if (which != -1) Mix_SetPanning(got, 255, 255);
    Mix_GroupChannel(got, core::group_of(sound->chunk));
    Ref<Sound> old, old_next;  // released after the lock
    {
      const std::lock_guard hold(core::voices_lock());
      auto& v = core::voices()[static_cast<std::size_t>(got)];
      v.playing = sound->chunk, v.next = nullptr;
      old = std::exchange(v.sound, sound), old_next = std::exchange(v.queued, Ref<Sound>());
    }
    return got;
  }
  void queue(const Ref<Sound>& sound) {
    core::need_mixer();
    if (!sound) throw_type_error("argument must be pygame.mixer.Sound, not None");
    if (!Mix_Playing(number)) {
      start(number, sound, 0, 0, 0);
      return;
    }
    now();
    Ref<Sound> old;
    const std::lock_guard hold(core::voices_lock());
    auto& v = voice();
    v.next = sound->chunk, old = std::exchange(v.queued, sound);
  }
  void stop() { core::need_mixer(), Mix_HaltChannel(number); }
  void pause() { core::need_mixer(), Mix_Pause(number); }
  void unpause() { core::need_mixer(), Mix_Resume(number); }
  void fadeout(const Int& time) { core::need_mixer(), Mix_FadeOutChannel(number, core::narrow(time)); }
  template <class V, class R = NoneType>
  void set_volume(const V& left, const R& right = R()) {
    core::need_mixer();
    int volume = core::read_volume(left);
    if (is_none(right)) {
      Mix_SetPanning(number, 255, 255);
    } else {
      const int r = core::read_volume(right);
      const auto part = [](int v) { return static_cast<Uint8>(std::clamp(v * 255 / 128, 0, 255)); };
      Mix_SetPanning(number, part(volume), part(r));
      volume = 128;
    }
    Mix_Volume(number, volume);
  }
  double get_volume() const { return core::need_mixer(), core::volume_of(Mix_Volume(number, -1)); }
  bool get_busy() const { return core::need_mixer(), Mix_Playing(number) != 0; }
  Ref<Sound> get_sound() { return core::need_mixer(), now(), voice().sound; }
  Ref<Sound> get_queue() { return core::need_mixer(), now(), voice().queued; }
  void set_endevent(const Int& type = 0) {
    core::need_mixer();
    const std::lock_guard hold(core::voices_lock());
    voice().event = core::narrow(type);
  }
  Int get_endevent() { return core::need_mixer(), Int(voice().event); }

  Any py_call_method(std::string_view name, const Args& args) override {
    using A = const BoundArgs&;
    using core::with_args;
    const auto number_of = [](A a, std::size_t i) { return a.has(i) ? a.get<Int>(i) : Int(0); };
    if (name == "play") return with_args(name, args, 1, {"Sound", "loops", "maxtime", "fade_ms"}, [&](A a) { play(a.get<Ref<Sound>>(0), number_of(a, 1), number_of(a, 2), number_of(a, 3)); });
    if (name == "queue") return with_args(name, args, 1, {"sound"}, [&](A a) { queue(a.get<Ref<Sound>>(0)); });
    if (name == "stop") return with_args(name, args, 0, {}, [&](A) { stop(); });
    if (name == "pause") return with_args(name, args, 0, {}, [&](A) { pause(); });
    if (name == "unpause") return with_args(name, args, 0, {}, [&](A) { unpause(); });
    if (name == "fadeout") return with_args(name, args, 1, {"time"}, [&](A a) { fadeout(a.get<Int>(0)); });
    if (name == "set_volume") return with_args(name, args, 1, {"left", "right"}, [&](A a) { set_volume(a[0], a.has(1) ? a[1] : Any(None)); });
    if (name == "get_volume") return with_args(name, args, 0, {}, [&](A) { return get_volume(); });
    if (name == "get_busy") return with_args(name, args, 0, {}, [&](A) { return get_busy(); });
    if (name == "get_sound") return with_args(name, args, 0, {}, [&](A) { return get_sound(); });
    if (name == "get_queue") return with_args(name, args, 0, {}, [&](A) { return get_queue(); });
    if (name == "set_endevent") return with_args(name, args, 0, {"type"}, [&](A a) { set_endevent(number_of(a, 0)); });
    if (name == "get_endevent") return with_args(name, args, 0, {}, [&](A) { return get_endevent(); });
    return Base::py_call_method(name, args);
  }

 private:
  core::Voice& voice() const {
    if (static_cast<std::size_t>(number) >= core::voices().size()) throw_error<IndexError>("invalid channel index");
    return core::voices()[static_cast<std::size_t>(number)];
  }
  void now() const {  // what the audio thread did, seen by the program
    core::Voice& v = voice();
    Ref<Sound> old, old_next;
    const std::lock_guard hold(core::voices_lock());
    if (!v.next && v.queued && v.playing == v.queued->chunk) old = std::exchange(v.sound, std::exchange(v.queued, Ref<Sound>()));
    else if (!v.playing) old = std::exchange(v.sound, Ref<Sound>()), old_next = std::exchange(v.queued, Ref<Sound>());
  }
  std::string_view shown_type() const override { return "pygame.mixer.Channel"; }
  std::string_view names() const override {
    return " play queue stop pause unpause fadeout set_volume get_volume get_busy get_sound get_queue set_endevent get_endevent ";
  }
};

inline Ref<Channel> Sound::play(const Int& loops, const Int& maxtime, const Int& fade_ms) {
  core::need_mixer();
  const int got = Channel::start(-1, Ref<Sound>(this), loops, maxtime, fade_ms);
  return got == -1 ? Ref<Channel>() : Ref<Channel>(new Channel(Int(got)));
}
inline Any Sound::py_call_method(std::string_view name, const Args& args) {
  using A = const BoundArgs&;
  using core::with_args;
  const auto number_of = [](A a, std::size_t i) { return a.has(i) ? a.get<Int>(i) : Int(0); };
  if (name == "play") return with_args(name, args, 0, {"loops", "maxtime", "fade_ms"}, [&](A a) { return play(number_of(a, 0), number_of(a, 1), number_of(a, 2)); });
  if (name == "stop") return with_args(name, args, 0, {}, [&](A) { stop(); });
  if (name == "fadeout") return with_args(name, args, 1, {"time"}, [&](A a) { fadeout(a.get<Int>(0)); });
  if (name == "set_volume") return with_args(name, args, 1, {"value"}, [&](A a) { set_volume(a[0]); });
  if (name == "get_volume") return with_args(name, args, 0, {}, [&](A) { return get_volume(); });
  if (name == "get_num_channels") return with_args(name, args, 0, {}, [&](A) { return get_num_channels(); });
  if (name == "get_length") return with_args(name, args, 0, {}, [&](A) { return get_length(); });
  if (name == "get_raw") return with_args(name, args, 0, {}, [&](A) { return get_raw(); });
  return Base::py_call_method(name, args);
}
}  // namespace py::pygame

namespace py::pygame_mixer {
using pygame::Channel;
using pygame::Sound;
using pygame::core::need_mixer;

inline void pre_init(const Int& frequency = 0, const Int& size = 0, const Int& channels = 0, const Int& buffer = 0) {
  auto& p = pygame::core::player();
  p.wanted_rate = pygame::core::narrow(frequency), p.wanted_format = pygame::core::narrow(size);
  p.wanted_channels = pygame::core::narrow(channels), p.wanted_buffer = pygame::core::narrow(buffer);
}
inline void quit() {
  using namespace pygame::core;
  if (!SDL_WasInit(SDL_INIT_AUDIO)) return;
  Mix_ChannelFinished(nullptr), Mix_HookMusicFinished(nullptr), Mix_SetPostMix(nullptr, nullptr);
  {
    const GilRelease free;
    Mix_HaltMusic(), Mix_HaltChannel(-1);
  }
  auto now = take(player().now), next = take(player().next);
  drop(now), drop(next), clear_old();
  player().since = -1;
  std::vector<Voice> old;
  {
    const std::lock_guard hold(voices_lock());
    old.swap(voices());
  }
  old.clear();
  Mix_CloseAudio();
  SDL_QuitSubSystem(SDL_INIT_AUDIO);
}
inline void init(const Int& frequency = 0, const Int& size = 0, const Int& channels = 0, const Int& buffer = 0) {
  using namespace pygame::core;
  auto& p = player();
  const auto choose = [](const Int& given, int before, int usual) { return given != 0 ? narrow(given) : before ? before : usual; };
  const int rate = choose(frequency, p.wanted_rate, 44100), bits = choose(size, p.wanted_format, -16), count = choose(channels, p.wanted_channels, 2);
  const int wanted = choose(buffer, p.wanted_buffer, 512);
  Uint16 format;  // the AUDIO_ constants of SDL; pygame has its own with the same names
  constexpr int big = SDL_BYTEORDER == SDL_BIG_ENDIAN ? 0x1000 : 0;
  switch (bits) {
    case 8: format = 0x0008; break;
    case -8: format = 0x8008; break;
    case 16: format = 0x0010 | big; break;
    case -16: format = 0x8010 | big; break;
    case 32: format = 0x8120 | big; break;
    default: throw_error<ValueError>("unsupported size " + std::to_string(bits));
  }
  int room = 256;
  while (room < wanted && room < 1 << 16) room *= 2;
  if (SDL_WasInit(SDL_INIT_AUDIO)) return;
  SDL_SetMainReady();
  if (SDL_InitSubSystem(SDL_INIT_AUDIO) != 0) fail_sdl();
  if (Mix_OpenAudioDevice(rate, format, count, room, nullptr, SDL_AUDIO_ALLOW_FREQUENCY_CHANGE | SDL_AUDIO_ALLOW_CHANNELS_CHANGE) != 0) {
    const std::string why = SDL_GetError();
    SDL_QuitSubSystem(SDL_INIT_AUDIO);
    fail(why);
  }
  own_events();
  static const int once = std::atexit([] {  // no sound is played while the program is taken down
    if (!SDL_WasInit(SDL_INIT_AUDIO)) return;
    Mix_ChannelFinished(nullptr), Mix_HookMusicFinished(nullptr), Mix_SetPostMix(nullptr, nullptr);
    Mix_CloseAudio();
  });
  static_cast<void>(once);
  {
    const std::lock_guard hold(voices_lock());
    voices() = std::vector<Voice>(static_cast<std::size_t>(Mix_AllocateChannels(-1)));
  }
  Mix_ChannelFinished(channel_ended);
  Mix_VolumeMusic(127);
}
inline Any get_init() {
  int rate = 0, channels = 0;
  Uint16 format = 0;
  if (!SDL_WasInit(SDL_INIT_AUDIO) || !Mix_QuerySpec(&rate, &format, &channels)) return None;
  const int bits = format & 0xff;
  return Any(Tuple<Int, Int, Int>{Int(rate), Int(format & ~0xff ? -bits : bits), Int(channels)});
}
inline void stop() { need_mixer(), Mix_HaltChannel(-1); }
inline void pause() { need_mixer(), Mix_Pause(-1); }
inline void unpause() { need_mixer(), Mix_Resume(-1); }
inline void fadeout(const Int& time) { need_mixer(), Mix_FadeOutChannel(-1, pygame::core::narrow(time)); }
inline bool get_busy() { return SDL_WasInit(SDL_INIT_AUDIO) && Mix_Playing(-1) != 0; }
inline Int get_num_channels() { return need_mixer(), Int(Mix_GroupCount(-1)); }
inline void set_num_channels(const Int& count) {
  need_mixer();
  const int wanted = pygame::core::narrow(count);
  const auto size = static_cast<std::size_t>(std::max(wanted, 0));
  std::vector<pygame::core::Voice> dropped;
  const auto resize = [&] {
    const std::lock_guard hold(pygame::core::voices_lock());
    auto& all = pygame::core::voices();
    for (std::size_t i = size; i < all.size(); ++i) dropped.push_back(all[i]);
    all.resize(size);
  };
  if (size > pygame::core::voices().size()) resize();
  Mix_AllocateChannels(wanted);
  if (size < pygame::core::voices().size()) resize();
}
inline Int set_reserved(const Int& count) { return need_mixer(), Int(Mix_ReserveChannels(pygame::core::narrow(count))); }
inline Ref<Channel> find_channel(const Any& force = false) {
  need_mixer();
  int found = Mix_GroupAvailable(-1);
  if (found == -1 && bool_(force)) found = Mix_GroupOldest(-1);
  return found == -1 ? Ref<Channel>() : Ref<Channel>(new Channel(Int(found)));
}
}  // namespace py::pygame_mixer

namespace py::pygame_mixer_music {
using namespace pygame::core;

inline MusicFile open(const Any& file, const Str& namehint) {
  MusicFile made;
  std::string name;
  SDL_RWops* from;
  if (read_path(file, name)) {
    if (!is_file(name)) fail(missing(name));  // here pygame.error, not FileNotFoundError
    from = open_path(name);
  } else {
    if (!file.object() || !file.hasattr("read")) fail("not a file object");
    made.data = read_file(file);
    // The text must not move: a short std::string would when `made` does.
    if (made.data.size() < 64) made.data.resize(64);
    from = SDL_RWFromConstMem(made.data.data(), static_cast<int>(made.data.size()));
    if (!from) fail_sdl();
  }
  const std::string hint = extension(namehint.to_std().empty() ? name : "x." + namehint.to_std());
  const Mix_MusicType type = hint == "wav" ? MUS_WAV : hint == "ogg" ? MUS_OGG : hint == "mp3" ? MUS_MP3 : hint == "flac" ? MUS_FLAC : hint == "opus" ? MUS_OPUS
                             : hint == "mid" || hint == "midi" ? MUS_MID : hint == "mod" || hint == "xm" || hint == "it" || hint == "s3m" ? MUS_MOD : MUS_NONE;
  {
    const GilRelease free;
    made.music = Mix_LoadMUSType_RW(from, type, 1);
  }
  if (!made.music) fail(Mix_GetError());
  return made;
}
inline void put(MusicFile& place, MusicFile file) {
  const std::lock_guard hold(player().lock);
  place = std::move(file);
}
inline void load(const Any& filename, const Str& namehint = "") {
  need_mixer();
  auto made = open(filename, namehint);
  auto old = take(player().now), next = take(player().next);
  {
    const GilRelease free;
    drop(old), drop(next), clear_old();
  }
  put(player().now, std::move(made));
}
inline void queue(const Any& filename, const Str& namehint = "", const Int& loops = 0) {
  need_mixer();
  auto made = open(filename, namehint);
  auto old = take(player().next);
  drop(old);
  player().next_loops = narrow(loops);
  put(player().next, std::move(made));
}
inline void unload() {
  need_mixer();
  auto old = take(player().now), next = take(player().next);
  const GilRelease free;
  drop(old), drop(next), clear_old();
}
template <class S = Int>
void play(const Int& loops = 0, const S& start = S(), const Int& fade_ms = 0) {
  need_mixer();
  double from;
  if (!read_float(start, from)) throw_type_error("must be real number, not " + type_name(start).to_std());
  auto& p = player();
  if (!p.now.music) fail("music not loaded");
  Mix_HookMusicFinished(music_ended);
  Mix_SetPostMix(music_heard, nullptr);
  p.heard = 0, p.since = static_cast<std::int64_t>(SDL_GetTicks64());
  const int volume = Mix_VolumeMusic(-1), again = narrow(loops), fade = narrow(fade_ms);
  int good;
  {
    const GilRelease free;
    good = Mix_FadeInMusicPos(p.now.music, again, fade, from);
    Mix_VolumeMusic(volume);
  }
  if (good == -1) fail(Mix_GetError());
  p.heard = 0, p.since = static_cast<std::int64_t>(SDL_GetTicks64());
  clear_old();
}
inline void stop() {
  need_mixer();
  auto next = take(player().next);
  {
    const GilRelease free;
    Mix_HaltMusic();
  }
  drop(next);
}
inline void fadeout(const Int& time) {
  need_mixer();
  const int ms = narrow(time);
  auto next = take(player().next);
  const GilRelease free;
  Mix_FadeOutMusic(ms);
  drop(next);
}
inline void pause() { need_mixer(), Mix_PauseMusic(); }
inline void unpause() {
  need_mixer(), Mix_ResumeMusic();
  if (player().since >= 0) player().since = static_cast<std::int64_t>(SDL_GetTicks64());
}
inline void rewind() { need_mixer(), Mix_RewindMusic(); }
template <class V>
void set_volume(const V& volume) { need_mixer(), Mix_VolumeMusic(read_volume(volume)); }
inline double get_volume() { return need_mixer(), volume_of(Mix_VolumeMusic(-1)); }
inline bool get_busy() { return need_mixer(), Mix_PlayingMusic() && !Mix_PausedMusic(); }
template <class P>
void set_pos(const P& pos) {
  need_mixer();
  double at;
  if (!read_float(pos, at)) throw_type_error("must be real number, not " + type_name(pos).to_std());
  if (Mix_SetMusicPosition(at) == -1) fail(Mix_GetError());
}
inline Int get_pos() {
  need_mixer();
  auto& p = player();
  const std::int64_t since = p.since;
  if (since < 0) return Int(-1);
  int rate = 0, channels = 0;
  Uint16 format = 0;
  Mix_QuerySpec(&rate, &format, &channels);
  std::int64_t ms = p.heard * 1000 / (frame_size() * std::max(rate, 1));
  if (!Mix_PausedMusic()) ms += static_cast<std::int64_t>(SDL_GetTicks64()) - since;
  return Int(ms);
}
inline void set_endevent(const Int& type = 0) { need_mixer(), player().event = narrow(type); }
inline Int get_endevent() { return need_mixer(), Int(player().event); }
}  // namespace py::pygame_mixer_music
