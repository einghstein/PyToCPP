// Python's zoneinfo: time zones from the computer's TZif files (RFC 8536).
#pragma once

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include "mod_datetime.hpp"

namespace py {
namespace zoneinfo {

class ZoneInfoNotFoundError : public PYRT_BASE KeyError {
 public:
  Str py_type_name() override { return "ZoneInfoNotFoundError"; }
  std::string_view py_module() override { return "zoneinfo"; }
};

namespace detail {
using datetime::detail::Wide;
using datetime::detail::floor_div;
using datetime::detail::kDay;
using datetime::detail::kEpochOrdinal;
using datetime::detail::kSecond;
using Seconds = std::int64_t;                               // since 1970

struct Kind {                                               // what the clocks do for some time
  Seconds offset = 0;
  bool summer = false;
  std::string name;
};
// When summer time starts or ends each year: "M3.5.0/2", "J60" or "59".
struct Rule {
  char form = 'M';
  int month = 0, week = 0, day = 0;
  Seconds time = 7200;
  Seconds in(int year) const {                              // on the clock before the change
    using datetime::detail::ordinal;
    std::int64_t at;
    if (form == 'M') {
      const std::int64_t first = ordinal(year, month, 1);
      at = first + ((day - first) % 7 + 7) % 7 + (week - 1) * 7;
      if (at >= first + datetime::detail::days_in_month(year, month)) at -= 7;
    } else {
      at = ordinal(year, 1, 1) + day;
      if (form == 'J') at = ordinal(year, 1, 1) + day - 1 + (day >= 60 && datetime::detail::days_in_month(year, 2) == 29);
    }
    return (at - kEpochOrdinal) * 86400 + time;
  }
};
struct Forever {                                            // the last line of the file: "CET-1CEST,M3.5.0,M10.5.0/3"
  Kind winter, summer;
  bool changes = false;
  Rule start, end;
};
[[noreturn]] PYRT_COLD inline void broken() { throw_value_error("PyToCPP: this time zone file is not understood"); }

class RuleReader {
 public:
  explicit RuleReader(std::string_view text) : s_(text) {}
  Forever read() {
    Forever f;
    f.winter = {0, false, name()};
    f.winter.offset = -time();
    if (s_.empty()) return f;
    f.changes = true;
    f.summer = {f.winter.offset + 3600, true, name()};
    if (!s_.empty() && s_[0] != ',') f.summer.offset = -time();
    f.start = rule();
    f.end = rule();
    if (!s_.empty()) broken();
    return f;
  }

 private:
  std::string name() {
    std::string out;
    if (take('<')) {
      while (!s_.empty() && s_[0] != '>') out += next();
      if (!take('>')) broken();
    } else {
      while (!s_.empty() && std::isalpha(static_cast<unsigned char>(s_[0]))) out += next();
    }
    if (out.empty()) broken();
    return out;
  }
  Seconds time() {
    const bool minus = take('-');
    if (!minus) take('+');
    Seconds t = number() * 3600;
    if (take(':')) t += number() * 60;
    if (take(':')) t += number();
    return minus ? -t : t;
  }
  Rule rule() {
    if (!take(',')) broken();
    Rule r;
    if (take('M')) {
      r.month = number();
      if (!take('.')) broken();
      r.week = number();
      if (!take('.')) broken();
      r.day = number();
      if (r.month < 1 || r.month > 12 || r.week < 1 || r.week > 5 || r.day > 6) broken();
    } else {
      r.form = take('J') ? 'J' : 'n';
      r.day = number();
    }
    if (take('/')) r.time = time();
    return r;
  }
  char next() {
    const char c = s_[0];
    s_.remove_prefix(1);
    return c;
  }
  bool take(char c) { return !s_.empty() && s_[0] == c ? next(), true : false; }
  int number() {
    if (s_.empty() || !std::isdigit(static_cast<unsigned char>(s_[0]))) broken();
    int n = 0;
    while (!s_.empty() && std::isdigit(static_cast<unsigned char>(s_[0])) && n < 100000) n = n * 10 + (next() - '0');
    return n;
  }
  std::string_view s_;
};

class Zone {
 public:
  explicit Zone(const std::string& data) {
    if (data.size() < 44 || data.compare(0, 4, "TZif") != 0) broken();
    std::size_t at = 0;
    const bool wide = data[4] != 0;                         // then the same follows with 64-bit times
    if (wide) at = 44 + size(data, 0, 4);
    if (at + 44 > data.size() || at + 44 + size(data, at, wide ? 8 : 4) > data.size()) broken();
    const std::size_t times = count(data, at, 32), kinds = count(data, at, 36), step = wide ? 8 : 4;
    const char* p = data.data() + at + 44;
    for (std::size_t i = 0; i < times; ++i) utc_.push_back(big(p + i * step, step));
    p += times * step;
    const char *which = p, *types = p + times, *names = types + kinds * 6;
    for (std::size_t i = 0; i < kinds; ++i)
      kinds_.push_back({big(types + i * 6, 4), types[i * 6 + 4] != 0, std::string(names + static_cast<unsigned char>(types[i * 6 + 5]))});
    if (kinds_.empty()) broken();
    for (std::size_t i = 0; i < times; ++i) {
      const auto k = static_cast<unsigned char>(which[i]);
      if (k >= kinds) broken();
      used_.push_back(k);
    }
    for (std::size_t i = 0; i < kinds; ++i)
      if (!kinds_[i].summer) {
        before_ = i;
        break;
      }
    for (std::size_t i = 0; i < times; ++i) {
      const Seconds a = kinds_[i ? used_[i - 1] : 0].offset, b = kinds_[used_[i]].offset;
      wall_[0].push_back(utc_[i] + std::max(a, b));
      wall_[1].push_back(utc_[i] + std::min(a, b));
    }
    std::string last;
    if (wide) {
      last = data.substr(at + 44 + size(data, at, 8));
      if (!last.empty() && last[0] == '\n') last.erase(0, 1);
      last = last.substr(0, last.find('\n'));
    }
    if (!last.empty()) after_ = RuleReader(last).read();
    else after_.winter = kinds_[times ? used_.back() : before_];
  }
  const Kind& at_wall(Seconds t, bool fold) const {
    const auto& wall = wall_[fold];
    const auto i = static_cast<std::size_t>(std::upper_bound(wall.begin(), wall.end(), t) - wall.begin());
    if (i < wall.size()) return i ? kinds_[used_[i - 1]] : kinds_[before_];
    if (!after_.changes) return after_.winter;
    const int year = year_of(t);
    Seconds start = after_.start.in(year), end = after_.end.in(year);
    const Seconds more = after_.summer.offset - after_.winter.offset;
    if (fold == (more >= 0)) end -= more;
    else start += more;
    return is_summer(t, start, end) ? after_.summer : after_.winter;
  }
  const Kind& at_utc(Seconds t, bool& fold) const {
    fold = false;
    const auto i = static_cast<std::size_t>(std::upper_bound(utc_.begin(), utc_.end(), t) - utc_.begin());
    if (!utc_.empty() && i == 0) return kinds_[before_];
    if (utc_.empty() || t > utc_.back()) {
      if (!after_.changes) {
        if (!utc_.empty()) {
          const Kind& previous = kinds_[utc_.size() > 1 ? used_[utc_.size() - 2] : before_];
          fold = previous.offset - after_.winter.offset > t - utc_.back();
        }
        return after_.winter;
      }
      const int year = year_of(t);
      const Seconds start = after_.start.in(year) - after_.winter.offset, end = after_.end.in(year) - after_.summer.offset;
      const Seconds more = after_.summer.offset - after_.winter.offset, twice = more > 0 ? end : start;
      fold = twice <= t && t < twice + std::abs(more);
      return is_summer(t, start, end) ? after_.summer : after_.winter;
    }
    const Kind &now = kinds_[used_[i - 1]], &previous = kinds_[i >= 2 ? used_[i - 2] : before_];
    fold = previous.offset - now.offset > t - utc_[i - 1];
    return now;
  }
  // The name and offset do not depend on the moment in zones such as UTC.
  const Kind* always() const { return utc_.empty() && !after_.changes ? &after_.winter : nullptr; }

 private:
  static bool is_summer(Seconds t, Seconds start, Seconds end) { return start < end ? start <= t && t < end : !(end <= t && t < start); }
  static int year_of(Seconds t) {
    const auto day = std::chrono::sys_days(std::chrono::days(floor_div<Seconds>(t, 86400)));
    return static_cast<int>(std::chrono::year_month_day(day).year());
  }
  static Seconds big(const char* p, std::size_t n) {
    std::uint64_t x = n == 4 && (*p & 0x80) ? ~std::uint64_t(0) : 0;
    for (std::size_t i = 0; i < n; ++i) x = x << 8 | static_cast<unsigned char>(p[i]);
    return static_cast<Seconds>(x);
  }
  static std::size_t count(const std::string& d, std::size_t at, std::size_t where) { return static_cast<std::size_t>(big(d.data() + at + where, 4)); }
  static std::size_t size(const std::string& d, std::size_t at, std::size_t step) {  // of what follows the header
    const std::size_t total = count(d, at, 32) * (step + 1) + count(d, at, 36) * 6 + count(d, at, 40) + count(d, at, 28) * (step + 4) +
                              count(d, at, 24) + count(d, at, 20);
    if (total > d.size()) broken();
    return total;
  }
  std::vector<Seconds> utc_, wall_[2];                      // when the clocks change; wall_[1]: for fold=1
  std::vector<std::size_t> used_;                           // to which of kinds_
  std::vector<Kind> kinds_;
  std::size_t before_ = 0;
  Forever after_;
};

inline std::vector<std::string> folders() {
  const char* given = std::getenv("PYTHONTZPATH");
  if (!given) return {"/usr/share/zoneinfo", "/usr/lib/zoneinfo", "/usr/share/lib/zoneinfo", "/etc/zoneinfo"};
  std::vector<std::string> out;
  std::string part;
  for (const char c : std::string(given) + ":") {
    if (c != ':') part += c;
    else if (!part.empty()) out.push_back(std::exchange(part, {}));
  }
  return out;
}
inline std::string contents(const std::string& key) {
  if (key.starts_with('/')) throw_value_error("ZoneInfo keys may not be absolute paths, got: " + key);
  const std::string normal = std::filesystem::path(key).lexically_normal().string();
  if (key.empty() || (normal != key && normal.size() != key.size())) throw_value_error("ZoneInfo keys must be normalized relative paths, got: " + key);
  if (normal == "." || normal.starts_with("..")) throw_value_error("ZoneInfo keys must refer to subdirectories of TZPATH, got: " + key);
  for (const std::string& folder : folders()) {
    const std::string path = folder + "/" + key;
    std::error_code no;
    if (!std::filesystem::is_regular_file(path, no)) continue;
    std::ifstream file(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(file), {}};
  }
  throw_new<ZoneInfoNotFoundError>(Str("No time zone found with key " + key));
}
inline Seconds seconds_of(Wide position) { return static_cast<Seconds>(floor_div<Wide>(position, kSecond) - Wide(kEpochOrdinal) * 86400); }
}  // namespace detail

class ZoneInfo final : public datetime::tzinfo {
  struct Hidden {};

 public:
  ZoneInfo(Hidden, std::shared_ptr<const detail::Zone> zone, const Str& key) : zone_(std::move(zone)), key_(key) {}
  static Ref<ZoneInfo> no_cache(const Str& key) { return load(key); }
  // ZoneInfo("UTC") is ZoneInfo("UTC")
  static Ref<ZoneInfo> py_make(const Str& key) {
    static std::mutex lock;
    static std::map<std::string, Ref<ZoneInfo>> all;
    const std::lock_guard hold(lock);
    Ref<ZoneInfo>& it = all[key.to_std()];
    if (!it.get()) {
      try {
        it = load(key);
      } catch (...) {
        all.erase(key.to_std());
        throw;
      }
    }
    return it;
  }
  Str key() const { return key_; }

  bool varies() const override { return zone_->always() == nullptr; }
  std::int64_t micros() const override { return zone_->always() ? zone_->always()->offset * detail::kSecond : 0; }
  Str name() const override { return zone_->always() ? Str(zone_->always()->name) : Str(None); }
  std::int64_t offset_at(detail::Wide local, bool fold) const override { return zone_->at_wall(detail::seconds_of(local), fold).offset * detail::kSecond; }
  Str name_at(detail::Wide local, bool fold) const override { return Str(zone_->at_wall(detail::seconds_of(local), fold).name); }
  std::int64_t offset_of_utc(detail::Wide utc, bool& fold) const override { return zone_->at_utc(detail::seconds_of(utc), fold).offset * detail::kSecond; }

  Str py_type_name() override { return "ZoneInfo"; }
  std::string_view py_module() override { return "zoneinfo"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }
  Str py_str() override { return key_; }
  Str py_repr() override { return "zoneinfo.ZoneInfo(key=" + repr(key_).to_std() + ")"; }
  Any py_getattr(std::string_view name) override {
    if (name == "key") return key_;
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "utcoffset") return Any(utcoffset(BoundArgs(method, args, {"dt"}, 1)[0]));
    if (method == "tzname") return Any(tzname(BoundArgs(method, args, {"dt"}, 1)[0]));
    return Object::py_call_method(method, args);
  }

 private:
  static Ref<ZoneInfo> load(const Str& key) {
    return Ref<ZoneInfo>(new ZoneInfo(Hidden{}, std::make_shared<const detail::Zone>(detail::contents(key.to_std())), key));
  }
  std::shared_ptr<const detail::Zone> zone_;
  Str key_;
};

inline Set<Str> available_timezones() {
  Set<Str> out = Set<Str>::make();
  for (const std::string& folder : detail::folders()) {
    std::error_code no;
    for (std::filesystem::recursive_directory_iterator it(folder, no), end; it != end; it.increment(no)) {
      if (no) break;
      const std::string key = it->path().string().substr(folder.size() + 1);
      if (it->is_directory(no)) {
        if (key == "right" || key == "posix") it.disable_recursion_pending();
        continue;
      }
      if (key == "posixrules") continue;
      std::ifstream file(it->path(), std::ios::binary);
      char head[4] = {};
      if (file.read(head, 4) && std::string_view(head, 4) == "TZif") out.add(Str(key));
    }
  }
  return out;
}

}  // namespace zoneinfo
}  // namespace py
