// Python's `time` module.
#pragma once

#include <chrono>
#include <ctime>
#include <thread>

#include "pyrt.hpp"

namespace py::time {

class struct_time : public Object {
 public:
  Int tm_year = 1970, tm_mon = 1, tm_mday = 1, tm_hour, tm_min, tm_sec, tm_wday, tm_yday = 1, tm_isdst;

  struct_time() = default;
  explicit struct_time(const std::tm& t)
      : tm_year(t.tm_year + 1900), tm_mon(t.tm_mon + 1), tm_mday(t.tm_mday), tm_hour(t.tm_hour), tm_min(t.tm_min),
        tm_sec(t.tm_sec), tm_wday((t.tm_wday + 6) % 7), tm_yday(t.tm_yday + 1), tm_isdst(t.tm_isdst) {}

  std::tm to_tm() const {
    const auto i = [](const Int& x) { return static_cast<int>(x.to_i64()); };
    std::tm t{};
    t.tm_year = i(tm_year) - 1900;
    t.tm_mon = i(tm_mon) - 1;
    t.tm_mday = i(tm_mday);
    t.tm_hour = i(tm_hour);
    t.tm_min = i(tm_min);
    t.tm_sec = i(tm_sec);
    t.tm_wday = (i(tm_wday) + 1) % 7;
    t.tm_yday = i(tm_yday) - 1;
    t.tm_isdst = i(tm_isdst);
    return t;
  }

  VTuple<Int> fields() const {
    return VTuple<Int>{tm_year, tm_mon, tm_mday, tm_hour, tm_min, tm_sec, tm_wday, tm_yday, tm_isdst};
  }
  Int __getitem__(const Int& i) const { return fields()[i]; }
  Int __len__() const { return 9; }
  Iter<Int> __iter__() const { return Iter<Int>(fields()); }

  Str py_type_name() override { return "struct_time"; }
  std::string_view py_module() override { return "time"; }
  Str py_repr() override {
    return fmt("time.struct_time(tm_year={}, tm_mon={}, tm_mday={}, tm_hour={}, tm_min={}, tm_sec={}, tm_wday={}, "
               "tm_yday={}, tm_isdst={})",
               tm_year, tm_mon, tm_mday, tm_hour, tm_min, tm_sec, tm_wday, tm_yday, tm_isdst);
  }
  Int py_len() override { return 9; }
  bool py_eq(const Any& other) override {
    const auto* t = dynamic_cast<struct_time*>(other.object());
    return t ? eq(fields(), t->fields()) : eq(Any(fields()), other);
  }
  Any py_getitem(const Any& key) override { return Any(fields()).getitem(key); }
  Iter<Any> py_iter() override { return Iter<Any>(fields()); }
  Any py_getattr(std::string_view name) override {
    static constexpr const char* kNames[] = {"tm_year", "tm_mon",  "tm_mday", "tm_hour", "tm_min",
                                             "tm_sec",  "tm_wday", "tm_yday", "tm_isdst"};
    for (int i = 0; i < 9; ++i)
      if (name == kNames[i]) return fields()[i];
    return Object::py_getattr(name);
  }
};

namespace detail {
inline Int read_clock(clockid_t clock) {
  timespec t{};
  ::clock_gettime(clock, &t);
  return Int(static_cast<std::int64_t>(t.tv_sec) * 1'000'000'000 + t.tv_nsec);
}
inline double read_clock_seconds(clockid_t clock) {
  timespec t{};
  ::clock_gettime(clock, &t);
  return static_cast<double>(t.tv_sec) + static_cast<double>(t.tv_nsec) * 1e-9;
}
inline std::time_t whole_seconds(const Any& secs) {
  return secs.is_none() ? std::time(nullptr) : static_cast<std::time_t>(std::floor(float_(secs)));
}

inline std::string strftime(const char* format, const std::tm& t) {
  if (!*format) return "";
  for (std::string buffer(256, '\0');; buffer.resize(buffer.size() * 2)) {
    const std::size_t n = std::strftime(buffer.data(), buffer.size(), format, &t);
    // 0 may also mean that the result is empty (%p in some locales).
    if (n > 0 || buffer.size() > 256 * std::string_view(format).size() + 4096) return buffer.substr(0, n);
  }
}
}  // namespace detail

// UTC offset etc. of the local time zone; constant while the program runs.
inline const Int timezone = (::tzset(), static_cast<std::int64_t>(::timezone));
inline const Int daylight = ::daylight;
inline const Int altzone = static_cast<std::int64_t>(::timezone) - (::daylight ? 3600 : 0);
inline const Tuple<Str, Str> tzname{Str(static_cast<const char*>(::tzname[0])), Str(static_cast<const char*>(::tzname[1]))};

inline double time() { return detail::read_clock_seconds(CLOCK_REALTIME); }
inline double perf_counter() { return detail::read_clock_seconds(CLOCK_MONOTONIC); }
inline double monotonic() { return detail::read_clock_seconds(CLOCK_MONOTONIC); }
inline double process_time() { return detail::read_clock_seconds(CLOCK_PROCESS_CPUTIME_ID); }
inline double thread_time() { return detail::read_clock_seconds(CLOCK_THREAD_CPUTIME_ID); }
inline Int time_ns() { return detail::read_clock(CLOCK_REALTIME); }
inline Int perf_counter_ns() { return detail::read_clock(CLOCK_MONOTONIC); }
inline Int monotonic_ns() { return detail::read_clock(CLOCK_MONOTONIC); }
inline Int process_time_ns() { return detail::read_clock(CLOCK_PROCESS_CPUTIME_ID); }

inline void sleep(double secs) {
  if (std::isnan(secs)) throw_error<ValueError>("Invalid value NaN (not a number)");
  if (secs < 0) throw_error<ValueError>("sleep length must be non-negative");
  if (secs > 9e9) throw_error<OverflowError>("timestamp too large to convert to C PyTime_t");
  GilRelease unlocked;
  std::this_thread::sleep_for(std::chrono::duration<double>(secs));
}

inline Ref<struct_time> localtime(const Any& secs = None) {
  const std::time_t t = detail::whole_seconds(secs);
  std::tm out{};
  ::localtime_r(&t, &out);
  return make<struct_time>(out);
}
inline Ref<struct_time> gmtime(const Any& secs = None) {
  const std::time_t t = detail::whole_seconds(secs);
  std::tm out{};
  ::gmtime_r(&t, &out);
  return make<struct_time>(out);
}
inline double mktime(const Ref<struct_time>& t) {
  std::tm fields = t->to_tm();
  return static_cast<double>(std::mktime(&fields));
}
inline Str strftime(const Str& format, const Ref<struct_time>& t = None) {
  return detail::strftime(format.to_std().c_str(), (t ? t : localtime())->to_tm());
}
inline Str asctime(const Ref<struct_time>& t = None) {
  return detail::strftime("%a %b %e %H:%M:%S %Y", (t ? t : localtime())->to_tm());
}
inline Str ctime(const Any& secs = None) { return asctime(localtime(secs)); }

}  // namespace py::time
