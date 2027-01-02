// Python's `datetime` module: date, time, datetime, timedelta, and timezone (a fixed offset).
#pragma once

#include "mod_time.hpp"

namespace py::datetime {

class timedelta;
class date;
class time;
class datetime;
class tzinfo;
class timezone;
// `date` and `time` are also method names of datetime; these names are not.
using DateRef = Ref<date>;
using TimeRef = Ref<time>;
using DateTimeRef = Ref<datetime>;
using DeltaRef = Ref<timedelta>;
using TzRef = Ref<tzinfo>;

inline const Int MINYEAR = 1;
inline const Int MAXYEAR = 9999;

namespace detail {
using Wide = __int128;  // microseconds; timedelta.max does not fit 64 bits
constexpr std::int64_t kSecond = 1'000'000, kDay = 86'400 * kSecond;
constexpr std::int64_t kEpochOrdinal = 719'163;  // of 1970-01-01

template <class T>
T floor_div(T a, T b) { return a / b - (a % b != 0 && (a % b < 0) != (b < 0) ? 1 : 0); }
template <class T>
T floor_mod(T a, T b) { return a - floor_div(a, b) * b; }
inline Wide round_half_even(Wide a, Wide b) {  // a / b
  const Wide q = floor_div(a, b), twice = 2 * (a - q * b);
  const Wide size = b < 0 ? -b : b, rest = twice < 0 ? -twice : twice;
  return rest > size || (rest == size && q % 2 != 0) ? q + 1 : q;
}

// Whole numbers exactly, fractions rounded to even microseconds by the caller.
inline void add_scaled(double value, std::int64_t unit, Wide& whole, double& fraction) {
  double integral = 0;
  fraction += std::modf(value, &integral) * static_cast<double>(unit);
  whole += static_cast<Wide>(integral) * unit;
}

inline std::int64_t ordinal(int year, int month, int day) {
  const std::chrono::year_month_day ymd{std::chrono::year(year), std::chrono::month(static_cast<unsigned>(month)),
                                        std::chrono::day(static_cast<unsigned>(day))};
  return std::chrono::sys_days(ymd).time_since_epoch().count() + kEpochOrdinal;
}
inline int days_in_month(int year, int month) {
  return static_cast<int>(ordinal(month == 12 ? year + 1 : year, month == 12 ? 1 : month + 1, 1) - ordinal(year, month, 1));
}
inline int to_int(const Int& x, int low, int high, const char* message) {
  if (x < low || x > high) throw_error<ValueError>(message);
  return static_cast<int>(x.to_i64());
}
template <class T>
T* as(const Any& x) { return dynamic_cast<T*>(x.object()); }

std::string clock_text(std::int64_t micros, std::string_view timespec);
std::int64_t clock_micros(const Int& hour, const Int& minute, const Int& second, const Int& microsecond);

// "+01:30", with seconds and microseconds only if there are some
inline std::string offset_text(std::int64_t micros, std::string_view separator = ":") {
  const std::int64_t size = micros < 0 ? -micros : micros;
  std::string text = clock_text(size, size % kSecond ? "microseconds" : size % (60 * kSecond) ? "seconds" : "minutes");
  if (separator.empty()) std::erase(text, ':');
  return (micros < 0 ? "-" : "+") + text;
}
}  // namespace detail

// ---- timedelta ---------------------------------------------------------------------------
class timedelta : public Object {
 public:
  explicit timedelta(double days = 0, double seconds = 0, double microseconds = 0, double milliseconds = 0,
                     double minutes = 0, double hours = 0, double weeks = 0) {
    double fraction = 0;
    detail::add_scaled(days, detail::kDay, micros_, fraction);
    detail::add_scaled(seconds, detail::kSecond, micros_, fraction);
    detail::add_scaled(microseconds, 1, micros_, fraction);
    detail::add_scaled(milliseconds, 1000, micros_, fraction);
    detail::add_scaled(minutes, 60 * detail::kSecond, micros_, fraction);
    detail::add_scaled(hours, 3600 * detail::kSecond, micros_, fraction);
    detail::add_scaled(weeks, 7 * detail::kDay, micros_, fraction);
    micros_ += static_cast<detail::Wide>(std::nearbyint(fraction));
    check();
  }
  static DeltaRef min() { return from_micros(-detail::Wide(999'999'999) * detail::kDay); }
  static DeltaRef max() { return from_micros(detail::Wide(1'000'000'000) * detail::kDay - 1); }
  static DeltaRef resolution() { return from_micros(1); }
  static DeltaRef from_micros(detail::Wide micros) {
    DeltaRef d = make<timedelta>();
    d->micros_ = micros;
    d->check();
    return d;
  }

  detail::Wide micros() const { return micros_; }
  Int days() const { return static_cast<std::int64_t>(detail::floor_div<detail::Wide>(micros_, detail::kDay)); }
  Int seconds() const { return within_day() / detail::kSecond; }
  Int microseconds() const { return within_day() % detail::kSecond; }
  double total_seconds() const { return static_cast<double>(micros_) / 1e6; }
  DeltaRef __abs__() const { return from_micros(micros_ < 0 ? -micros_ : micros_); }

  Str py_type_name() override { return "timedelta"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "datetime"; }
  Str py_repr() override {
    std::string parts;
    const auto part = [&](const char* name, const Int& value) {
      if (value != 0) parts += (parts.empty() ? "" : ", ") + (name + ("=" + str(value).to_std()));
    };
    part("days", days());
    part("seconds", seconds());
    part("microseconds", microseconds());
    return "datetime.timedelta(" + (parts.empty() ? "0" : parts) + ")";
  }
  Str py_str() override {
    const std::int64_t s = within_day() / detail::kSecond, us = within_day() % detail::kSecond;
    char clock[40];
    int n = std::snprintf(clock, sizeof clock, "%d:%02d:%02d", static_cast<int>(s / 3600), static_cast<int>(s / 60 % 60),
                          static_cast<int>(s % 60));
    if (us) std::snprintf(clock + n, sizeof clock - static_cast<std::size_t>(n), ".%06d", static_cast<int>(us));
    if (days() == 0) return static_cast<const char*>(clock);
    return fmt("{} day{}, {}", days(), days() == 1 || days() == -1 ? "" : "s", Str(static_cast<const char*>(clock)));
  }
  bool py_bool() override { return micros_ != 0; }
  Int py_hash() override { return hash(Tuple<Int, Int, Int>(days(), seconds(), microseconds())); }
  bool py_eq(const Any& other) override {
    const auto* d = detail::as<timedelta>(other);
    return d && micros_ == d->micros_;
  }
  bool py_lt(const Any& other) override { return compare(other, "<") < 0; }
  bool py_le(const Any& other) override { return compare(other, "<=") <= 0; }
  bool py_gt(const Any& other) override { return compare(other, ">") > 0; }
  bool py_ge(const Any& other) override { return compare(other, ">=") >= 0; }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_divmod(const Any& other, bool reflected, Any& result) override {
    Any quotient, rest;
    if (!detail::as<timedelta>(other) || !py_binop(BinOp::FloorDiv, other, reflected, quotient) ||
        !py_binop(BinOp::Mod, other, reflected, rest)) return false;
    result = Tuple<Any, Any>(quotient, rest);
    return true;
  }
  bool py_has_divmod() override { return true; }
  bool py_unary(UnaryOp op, Any& result) override {
    if (op == UnaryOp::Invert) return false;
    result = op == UnaryOp::Neg ? from_micros(-micros_) : op == UnaryOp::Abs ? __abs__() : self(this);
    return true;
  }
  Any py_getattr(std::string_view name) override {
    if (name == "days") return days();
    if (name == "seconds") return seconds();
    if (name == "microseconds") return microseconds();
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "total_seconds") return total_seconds();
    return Object::py_call_method(name, args);
  }

 private:
  std::int64_t within_day() const { return static_cast<std::int64_t>(detail::floor_mod<detail::Wide>(micros_, detail::kDay)); }
  void check() const {
    const auto d = detail::floor_div<detail::Wide>(micros_, detail::kDay);
    if (d < -999'999'999 || d > 999'999'999)
      throw_error<OverflowError>("days=" + std::to_string(static_cast<std::int64_t>(d)) + "; must have magnitude <= 999999999");
  }
  int compare(const Any& other, const char* op) const {
    const auto* d = detail::as<timedelta>(other);
    if (!d) throw_type_error(std::string("'") + op + "' not supported between instances of 'datetime.timedelta' and '" + type_name_std(other) + "'");
    return micros_ < d->micros_ ? -1 : micros_ > d->micros_;
  }

  detail::Wide micros_ = 0;
};

// ---- tzinfo --------------------------------------------------------------------------------------
class tzinfo : public Object {
 public:
  virtual std::int64_t micros() const = 0;  // to add to UTC
  virtual Str name() const = 0;
  // Zones with summer time (zoneinfo) depend on the moment.  `local` is microseconds on the clock since the day
  // before 0001-01-01; `fold` is which of the two, where the clock shows a time twice.
  virtual bool varies() const { return false; }
  virtual std::int64_t offset_at(detail::Wide, bool) const { return micros(); }
  virtual Str name_at(detail::Wide, bool) const { return name(); }
  virtual std::int64_t offset_of_utc(detail::Wide, bool& fold) const { return fold = false, micros(); }
  DeltaRef utcoffset(const Any& moment) const;
  Str tzname(const Any& moment) const;
};

class timezone final : public tzinfo {
 public:
  explicit timezone(const DeltaRef& offset, const Str& name = None) : micros_(static_cast<std::int64_t>(offset->micros())), name_(name) {
    if (offset->micros() <= -detail::kDay || offset->micros() >= detail::kDay)
      throw_error<ValueError>("offset must be a timedelta strictly between -timedelta(hours=24) and timedelta(hours=24), not " +
                              offset->py_repr().to_std() + ".");
  }
  static Ref<timezone> of(std::int64_t micros, const Str& name = None) { return make<timezone>(timedelta::from_micros(micros), name); }
  static Ref<timezone> utc() {
    static const Ref<timezone> it = of(0);
    return it;
  }
  static Ref<timezone> min() { return of(-(detail::kDay - 60 * detail::kSecond)); }
  static Ref<timezone> max() { return of(detail::kDay - 60 * detail::kSecond); }

  std::int64_t micros() const override { return micros_; }
  Str name() const override { return !is_none(name_) ? name_ : micros_ == 0 ? Str("UTC") : Str("UTC" + detail::offset_text(micros_)); }

  Str py_type_name() override { return "timezone"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "datetime"; }
  Str py_str() override { return name(); }
  Str py_repr() override {
    if (micros_ == 0 && is_none(name_)) return "datetime.timezone.utc";
    const Str offset = timedelta::from_micros(micros_)->py_repr();
    return is_none(name_) ? fmt("datetime.timezone({})", offset) : fmt("datetime.timezone({}, {!r})", offset, name_);
  }
  Int py_hash() override { return hash(Int(micros_)); }
  bool py_eq(const Any& other) override { return detail::as<timezone>(other) && detail::as<timezone>(other)->micros_ == micros_; }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "utcoffset") return Any(utcoffset(BoundArgs(method, args, {"dt"}, 1)[0]));
    if (method == "tzname") return tzname(BoundArgs(method, args, {"dt"}, 1)[0]);
    return Object::py_call_method(method, args);
  }

 private:
  std::int64_t micros_;
  Str name_;
};
inline const Ref<timezone> UTC = timezone::utc();

// ---- date ------------------------------------------------------------------------------------
class date : public Object {
 public:
  date(const Int& year, const Int& month, const Int& day) {
    if (year < 1 || year > 9999) throw_error<ValueError>("year " + str(year).to_std() + " is out of range");
    year_ = static_cast<int>(year.to_i64());
    month_ = detail::to_int(month, 1, 12, "month must be in 1..12");
    day_ = detail::to_int(day, 1, detail::days_in_month(year_, month_), "day is out of range for month");
  }
  static DateRef min() { return make<date>(1, 1, 1); }
  static DateRef max() { return make<date>(9999, 12, 31); }
  static DeltaRef resolution() { return make<timedelta>(1.0); }
  static DateRef today();
  static DateRef fromtimestamp(double timestamp);
  static DateRef fromordinal(const Int& ordinal) {
    if (ordinal < 1) throw_error<ValueError>("ordinal must be >= 1");
    if (ordinal > 3'652'059) throw_error<OverflowError>("date value out of range");
    const std::chrono::year_month_day ymd{std::chrono::sys_days(std::chrono::days(ordinal.to_i64() - detail::kEpochOrdinal))};
    return make<date>(static_cast<int>(ymd.year()), static_cast<unsigned>(ymd.month()), static_cast<unsigned>(ymd.day()));
  }
  static DateRef fromisoformat(const Str& s);

  Int year() const { return year_; }
  Int month() const { return month_; }
  Int day() const { return day_; }
  Int toordinal() const { return detail::ordinal(year_, month_, day_); }
  Int weekday() const { return (detail::ordinal(year_, month_, day_) + 6) % 7; }
  Int isoweekday() const { return weekday() + 1; }
  Tuple<Int, Int, Int> isocalendar() const {
    // The ISO year is the year of this week's Thursday.
    const Int thursday = toordinal() - weekday() + 3;
    const Int iso_year = fromordinal(thursday)->year();
    const Int first = detail::ordinal(static_cast<int>(iso_year.to_i64()), 1, 1);
    return {iso_year, floordiv(thursday - first, 7) + 1, isoweekday()};
  }
  Str isoformat() const { return date_text(); }
  Str ctime() const { return strftime("%a %b %e %H:%M:%S %Y"); }
  Str strftime(const Str& format) const;
  DateRef replace(const Any& year = None, const Any& month = None, const Any& day = None) const {
    return make<date>(or_else(year, year_), or_else(month, month_), or_else(day, day_));
  }

  virtual std::int64_t micros_of_day() const { return 0; }
  virtual const tzinfo* zone() const { return nullptr; }
  virtual std::int64_t offset(bool) const { return 0; }     // of the zone, at this time
  virtual bool is_fold() const { return false; }

  Str py_type_name() override { return "date"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "datetime"; }
  Str py_repr() override { return fmt("datetime.date({}, {}, {})", year_, month_, day_); }
  Str py_str() override { return date_text(); }
  Str py_format(const Str& spec) override { return truthy(spec) ? strftime(spec) : py_str(); }
  Int py_hash() override {
    const detail::Wide at = local_position() - offset(false);
    return hash(Tuple<Int, Int>(static_cast<std::int64_t>(detail::floor_div<detail::Wide>(at, detail::kDay)),
                                static_cast<std::int64_t>(detail::floor_mod<detail::Wide>(at, detail::kDay))));
  }
  bool py_eq(const Any& other) override {
    const auto* d = detail::as<date>(other);
    if (!d || typeid(*d) != typeid(*this) || !zone() != !d->zone()) return false;
    if (zone() == d->zone()) return local_position() == d->local_position();
    // A time that is there twice, or not at all, is never equal to one of another zone.
    if (offset(false) != offset(true) || d->offset(false) != d->offset(true)) return false;
    return position() == d->position();
  }
  bool py_lt(const Any& other) override { return compare(other, "<") < 0; }
  bool py_le(const Any& other) override { return compare(other, "<=") <= 0; }
  bool py_gt(const Any& other) override { return compare(other, ">") > 0; }
  bool py_ge(const Any& other) override { return compare(other, ">=") >= 0; }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  Any py_getattr(std::string_view name) override {
    if (name == "year") return year_;
    if (name == "month") return month_;
    if (name == "day") return day_;
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "isoformat") return BoundArgs(name, args, {}, 0), isoformat();
    if (name == "strftime") return strftime(BoundArgs("strftime", args, {"format"}, 1).get<Str>(0));
    if (name == "weekday") return weekday();
    if (name == "isoweekday") return isoweekday();
    if (name == "toordinal") return toordinal();
    if (name == "isocalendar" && args.pos.empty()) return Any(isocalendar());
    if (name == "ctime" && args.pos.empty()) return ctime();
    if (name == "replace") {
      const BoundArgs a(name, args, {"year", "month", "day"}, 0);
      return Any(replace(a[0], a[1], a[2]));
    }
    return Object::py_call_method(name, args);
  }

  // Microseconds since the day before 0001-01-01: on the clock, and in UTC if the zone is known.
  detail::Wide local_position() const {
    return static_cast<detail::Wide>(detail::ordinal(year_, month_, day_)) * detail::kDay + micros_of_day();
  }
  detail::Wide position() const { return local_position() - offset(is_fold()); }

 protected:
  static Int or_else(const Any& value, int otherwise) { return value.is_none() ? Int(otherwise) : cast<Int>(value); }
  std::string date_text() const {
    char text[16];
    std::snprintf(text, sizeof text, "%04u-%02u-%02u", static_cast<unsigned>(year_) % 10000U, static_cast<unsigned>(month_) % 100U,
                  static_cast<unsigned>(day_) % 100U);
    return text;
  }
  int compare(const Any& other, const char* op) const {
    const auto* d = detail::as<date>(other);
    if (!d || typeid(*d) != typeid(*this))
      throw_type_error(std::string("'") + op + "' not supported between instances of 'datetime." +
                       const_cast<date*>(this)->py_type_name().to_std() + "' and '" + (d ? "datetime." : "") +
                       type_name_std(other) + "'");
    if (!zone() != !d->zone()) throw_type_error("can't compare offset-naive and offset-aware datetimes");
    const bool same = zone() == d->zone();                  // then the clocks are compared
    const detail::Wide a = same ? local_position() : position(), b = same ? d->local_position() : d->position();
    return a < b ? -1 : a > b;
  }

  int year_ = 1, month_ = 1, day_ = 1;
};

// ---- time --------------------------------------------------------------------------------------
class time : public Object {
 public:
  static TimeRef min() { return make<time>(); }
  static TimeRef max() { return make<time>(23, 59, 59, 999'999); }
  static DeltaRef resolution() { return timedelta::resolution(); }
  explicit time(const Int& hour = 0, const Int& minute = 0, const Int& second = 0, const Int& microsecond = 0)
      : micros_(detail::clock_micros(hour, minute, second, microsecond)) {}

  static TimeRef fromisoformat(const Str& s);

  Int hour() const { return micros_ / (3600 * detail::kSecond); }
  Int minute() const { return micros_ / (60 * detail::kSecond) % 60; }
  Int second() const { return micros_ / detail::kSecond % 60; }
  Int microsecond() const { return micros_ % detail::kSecond; }
  std::int64_t micros_of_day() const { return micros_; }
  Str isoformat(const Str& timespec = "auto") const { return detail::clock_text(micros_, timespec.view()); }
  TimeRef replace(const Any& hour = None, const Any& minute = None, const Any& second = None, const Any& microsecond = None) const {
    const auto part = [](const Any& value, const Int& otherwise) { return value.is_none() ? otherwise : cast<Int>(value); };
    return make<time>(part(hour, this->hour()), part(minute, this->minute()), part(second, this->second()),
                      part(microsecond, this->microsecond()));
  }
  Str strftime(const Str& format) const;

  Str py_type_name() override { return "time"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "datetime"; }
  Str py_str() override { return isoformat(); }
  Str py_repr() override {
    if (microsecond() != 0) return fmt("datetime.time({}, {}, {}, {})", hour(), minute(), second(), microsecond());
    if (second() != 0) return fmt("datetime.time({}, {}, {})", hour(), minute(), second());
    return fmt("datetime.time({}, {})", hour(), minute());
  }
  Str py_format(const Str& spec) override { return truthy(spec) ? strftime(spec) : py_str(); }
  Int py_hash() override { return hash(Int(micros_)); }
  bool py_eq(const Any& other) override { return detail::as<time>(other) && micros_ == detail::as<time>(other)->micros_; }
  bool py_lt(const Any& other) override { return micros_ < cast<TimeRef>(other)->micros_; }
  bool py_le(const Any& other) override { return micros_ <= cast<TimeRef>(other)->micros_; }
  bool py_gt(const Any& other) override { return micros_ > cast<TimeRef>(other)->micros_; }
  bool py_ge(const Any& other) override { return micros_ >= cast<TimeRef>(other)->micros_; }
  Any py_getattr(std::string_view name) override {
    if (name == "hour") return hour();
    if (name == "minute") return minute();
    if (name == "second") return second();
    if (name == "microsecond") return microsecond();
    if (name == "tzinfo") return None;
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "isoformat") return isoformat(BoundArgs(name, args, {"timespec"}, 0).get<Str>(0, "auto"));
    if (name == "strftime") return strftime(BoundArgs(name, args, {"format"}, 1).get<Str>(0));
    if (name == "replace") {
      const BoundArgs a(name, args, {"hour", "minute", "second", "microsecond"}, 0);
      return Any(replace(a[0], a[1], a[2], a[3]));
    }
    return Object::py_call_method(name, args);
  }

 private:
  std::int64_t micros_;
};

// ---- datetime -------------------------------------------------------------------------------------
class datetime : public date {
 public:
  datetime(const Int& year, const Int& month, const Int& day, const Int& hour = 0, const Int& minute = 0,
           const Int& second = 0, const Int& microsecond = 0, const TzRef& tzinfo = None, const Int& fold = 0)
      : py::datetime::date(year, month, day), micros_(detail::clock_micros(hour, minute, second, microsecond)), zone_(tzinfo),
        fold_(detail::to_int(fold, 0, 1, "fold must be either 0 or 1") != 0) {}

  static DateTimeRef min() { return make<datetime>(1, 1, 1); }
  static DateTimeRef max() { return make<datetime>(9999, 12, 31, 23, 59, 59, 999'999); }
  static DeltaRef resolution() { return timedelta::resolution(); }
  static DateTimeRef from_position(detail::Wide micros, const TzRef& zone = None, bool fold = false) {
    const DateRef day = fromordinal_date(static_cast<std::int64_t>(detail::floor_div<detail::Wide>(micros, detail::kDay)));
    DateTimeRef d = make<datetime>(day->year(), day->month(), day->day());
    d->micros_ = static_cast<std::int64_t>(detail::floor_mod<detail::Wide>(micros, detail::kDay));
    d->zone_ = zone;
    d->fold_ = fold;
    return d;
  }
  static DateTimeRef from_tm(const std::tm& t, std::int64_t micros = 0) {
    return make<datetime>(t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, std::min(t.tm_sec, 59), micros);
  }
  static DateTimeRef now(const TzRef& tz = None) { return is_none(tz) ? from_clock(false) : from_clock(true)->from_utc(tz); }
  static DateTimeRef today() { return now(); }
  static DateTimeRef utcnow() { return from_clock(true); }
  static DateTimeRef fromtimestamp(double timestamp, const TzRef& tz = None) {
    double whole = std::floor(timestamp);
    auto micros = static_cast<std::int64_t>(std::nearbyint((timestamp - whole) * 1e6));
    if (micros == detail::kSecond) {
      whole += 1;
      micros = 0;
    }
    const auto t = static_cast<std::time_t>(whole);
    std::tm fields{};
    if (!is_none(tz)) return ::gmtime_r(&t, &fields), from_tm(fields, micros)->from_utc(tz);
    ::localtime_r(&t, &fields);
    const DateTimeRef d = from_tm(fields, micros);
    d->fold_ = is_second(t, fields);
    return d;
  }
  static DateTimeRef fromordinal(const Int& ordinal) {
    const DateRef d = fromordinal_date(ordinal);
    return make<datetime>(d->year(), d->month(), d->day());
  }
  static DateTimeRef fromisoformat(const Str& s);
  static DateTimeRef strptime(const Str& s, const Str& format);
  static DateTimeRef combine(const DateRef& day, const TimeRef& clock, const TzRef& tz = None) {
    return make<datetime>(day->year(), day->month(), day->day(), clock->hour(), clock->minute(), clock->second(), clock->microsecond(), tz);
  }

  Int hour() const { return micros_ / (3600 * detail::kSecond); }
  Int minute() const { return micros_ / (60 * detail::kSecond) % 60; }
  Int second() const { return micros_ / detail::kSecond % 60; }
  Int microsecond() const { return micros_ % detail::kSecond; }
  Int fold() const { return fold_ ? 1 : 0; }
  std::int64_t micros_of_day() const override { return micros_; }
  DateRef date() const { return make<py::datetime::date>(year_, month_, day_); }
  TimeRef time() const { return make<py::datetime::time>(hour(), minute(), second(), microsecond()); }
  double timestamp() const;
  TzRef tzinfo() const { return zone_; }
  const py::datetime::tzinfo* zone() const override { return zone_.get(); }
  std::int64_t offset(bool fold) const override { return zone_.get() ? zone_->offset_at(local_position(), fold) : 0; }
  bool is_fold() const override { return fold_; }
  DeltaRef utcoffset() const { return is_none(zone_) ? DeltaRef(None) : timedelta::from_micros(offset(fold_)); }
  Str tzname() const { return is_none(zone_) ? Str(None) : zone_->name_at(local_position(), fold_); }
  // The same moment on the clocks of another zone; a naive time is one of the computer's zone.
  DateTimeRef astimezone(const TzRef& tz = None) const {
    const detail::Wide utc = is_none(zone_) ? position() - system_zone(moment())->micros() : position();
    const TzRef zone = is_none(tz) ? TzRef(system_zone(moment())) : tz;
    bool fold = false;
    const std::int64_t add = zone->offset_of_utc(utc, fold);
    return from_position(utc + add, zone, fold);
  }
  DateTimeRef replace(const Any& year = None, const Any& month = None, const Any& day = None, const Any& hour = None,
                      const Any& minute = None, const Any& second = None, const Any& microsecond = None,
                      const Any& tzinfo = false, const Any& fold = None) const {  // false: as it is
    const auto part = [](const Any& value, const Int& otherwise) { return value.is_none() ? otherwise : cast<Int>(value); };
    return make<datetime>(or_else(year, year_), or_else(month, month_), or_else(day, day_), part(hour, this->hour()),
                          part(minute, this->minute()), part(second, this->second()), part(microsecond, this->microsecond()),
                          tzinfo.is_bool() ? zone_ : cast<TzRef>(tzinfo), part(fold, this->fold()));
  }
  Str isoformat(const Str& sep = "T", const Str& timespec = "auto") const {
    return date_text() + sep.to_std() + detail::clock_text(micros_, timespec.view()) +
           (is_none(zone_) ? "" : detail::offset_text(offset(fold_)));
  }

  Str py_type_name() override { return "datetime"; }
  Str py_str() override { return isoformat(" "); }
  Str py_repr() override {
    std::string text = fmt("datetime.datetime({}, {}, {}, {}, {}", year_, month_, day_, hour(), minute()).to_std();
    if (second() != 0 || microsecond() != 0) text += ", " + str(second()).to_std();
    if (microsecond() != 0) text += ", " + str(microsecond()).to_std();
    if (fold_) text += ", fold=1";
    if (!is_none(zone_)) text += ", tzinfo=" + repr(zone_).to_std();
    return text + ")";
  }
  Any py_getattr(std::string_view name) override {
    if (name == "hour") return hour();
    if (name == "minute") return minute();
    if (name == "second") return second();
    if (name == "microsecond") return microsecond();
    if (name == "fold") return fold();
    if (name == "tzinfo") return Any(zone_);
    return py::datetime::date::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "timestamp") return BoundArgs(name, args, {}, 0), timestamp();
    if (name == "date") return BoundArgs(name, args, {}, 0), Any(date());
    if (name == "time") return BoundArgs(name, args, {}, 0), Any(time());
    if (name == "utcoffset") return BoundArgs(name, args, {}, 0), Any(utcoffset());
    if (name == "tzname") return BoundArgs(name, args, {}, 0), Any(tzname());
    if (name == "astimezone") return Any(astimezone(BoundArgs(name, args, {"tz"}, 0).get<TzRef>(0, None)));
    if (name == "isoformat") {
      const BoundArgs a(name, args, {"sep", "timespec"}, 0);
      return isoformat(a.get<Str>(0, "T"), a.get<Str>(1, "auto"));
    }
    if (name == "replace") {
      const BoundArgs a(name, args, {"year", "month", "day", "hour", "minute", "second", "microsecond", "tzinfo", "fold"}, 0);
      return Any(replace(a[0], a[1], a[2], a[3], a[4], a[5], a[6], a.get<Any>(7, false), a[8]));
    }
    return py::datetime::date::py_call_method(name, args);
  }

 private:
  static DateRef fromordinal_date(const Int& ordinal) {
    if (ordinal < 1) throw_error<OverflowError>("date value out of range");
    return py::datetime::date::fromordinal(ordinal);
  }
  static DateTimeRef from_clock(bool utc) {
    timespec t{};
    ::clock_gettime(CLOCK_REALTIME, &t);
    std::tm fields{};
    if (utc) ::gmtime_r(&t.tv_sec, &fields);
    else ::localtime_r(&t.tv_sec, &fields);
    const DateTimeRef d = from_tm(fields, t.tv_nsec / 1000);
    d->fold_ = !utc && is_second(t.tv_sec, fields);
    return d;
  }
  DateTimeRef from_utc(const TzRef& zone) const {
    bool fold = false;
    const std::int64_t add = zone->offset_of_utc(local_position(), fold);
    return from_position(local_position() + add, zone, fold);
  }
  // Do the computer's clocks show this time for the second time?  Then `other` is the moment of the first.
  static bool is_second(std::time_t at, const std::tm& shown) { return other_moment(at, shown) < at; }
  static std::time_t other_moment(std::time_t at, const std::tm& shown) {
    for (const int summer : {0, 1}) {
      std::tm asked = shown, seen{};
      asked.tm_isdst = summer;
      const std::time_t found = std::mktime(&asked);
      if (found == at || found == -1) continue;
      ::localtime_r(&found, &seen);
      if (seen.tm_sec == shown.tm_sec && seen.tm_min == shown.tm_min && seen.tm_hour == shown.tm_hour && seen.tm_mday == shown.tm_mday) return found;
    }
    return at;
  }
  std::time_t moment() const;                             // seconds since 1970
  static Ref<timezone> system_zone(std::time_t moment);  // the computer's zone

  std::int64_t micros_ = 0;
  TzRef zone_;
  bool fold_ = false;
};
inline DeltaRef tzinfo::utcoffset(const Any& moment) const {
  const auto* d = detail::as<datetime>(moment);
  if (varies() && !d) return None;
  return timedelta::from_micros(d ? offset_at(d->local_position(), d->is_fold()) : micros());
}
inline Str tzinfo::tzname(const Any& moment) const {
  const auto* d = detail::as<datetime>(moment);
  if (varies() && !d) return None;
  return d ? name_at(d->local_position(), d->is_fold()) : name();
}

// ---- Arithmetic -------------------------------------------------------------------------------------
inline DeltaRef operator+(const DeltaRef& a, const DeltaRef& b) { return timedelta::from_micros(a->micros() + b->micros()); }
inline DeltaRef operator-(const DeltaRef& a, const DeltaRef& b) { return timedelta::from_micros(a->micros() - b->micros()); }
inline DeltaRef operator-(const DeltaRef& a) { return timedelta::from_micros(-a->micros()); }
inline DeltaRef operator+(const DeltaRef& a) { return a; }
inline DeltaRef neg(const DeltaRef& a) { return -a; }
inline DeltaRef pos(const DeltaRef& a) { return a; }

template <IntLike N>
DeltaRef operator*(const DeltaRef& a, const N& n) { return timedelta::from_micros(a->micros() * Int(n).to_i64()); }
template <std::floating_point N>
DeltaRef operator*(const DeltaRef& a, const N& x) {  // exactly, then rounded to even, as CPython
  int exponent = 0;
  const auto mantissa = static_cast<std::int64_t>(std::ldexp(std::frexp(static_cast<double>(x), &exponent), 53));
  exponent -= 53;
  if (mantissa == 0) return timedelta::from_micros(0);
  if (exponent >= 0 || exponent < -120 || a->micros() > (detail::Wide(1) << 73) || a->micros() < -(detail::Wide(1) << 73))
    return timedelta::from_micros(static_cast<detail::Wide>(std::nearbyint(static_cast<double>(a->micros()) * static_cast<double>(x))));
  return timedelta::from_micros(detail::round_half_even(a->micros() * mantissa, detail::Wide(1) << -exponent));
}
template <Number N>
DeltaRef operator*(const N& n, const DeltaRef& a) { return a * n; }

inline double truediv(const DeltaRef& a, const DeltaRef& b) {
  if (b->micros() == 0) throw_error<ZeroDivisionError>("division by zero");
  return static_cast<double>(a->micros()) / static_cast<double>(b->micros());
}
template <Number N>
DeltaRef truediv(const DeltaRef& a, const N& n) {
  if (n == 0) throw_error<ZeroDivisionError>(IntLike<N> ? "integer division or modulo by zero" : "division by zero");
  if (const double x = py::cast<double>(n); x == std::floor(x) && std::fabs(x) < 9e15)
    return timedelta::from_micros(detail::round_half_even(a->micros(), static_cast<std::int64_t>(x)));
  return timedelta::from_micros(static_cast<detail::Wide>(std::nearbyint(static_cast<double>(a->micros()) / py::cast<double>(n))));
}
inline Int floordiv(const DeltaRef& a, const DeltaRef& b) {
  if (b->micros() == 0) throw_error<ZeroDivisionError>("integer division or modulo by zero");
  return static_cast<std::int64_t>(detail::floor_div(a->micros(), b->micros()));
}
template <IntLike N>
DeltaRef floordiv(const DeltaRef& a, const N& n) {
  if (n == 0) throw_error<ZeroDivisionError>("integer division or modulo by zero");
  return timedelta::from_micros(detail::floor_div<detail::Wide>(a->micros(), Int(n).to_i64()));
}
inline DeltaRef mod(const DeltaRef& a, const DeltaRef& b) {
  if (b->micros() == 0) throw_error<ZeroDivisionError>("integer modulo by zero");
  return timedelta::from_micros(detail::floor_mod(a->micros(), b->micros()));
}

inline DateRef shift(const date& d, detail::Wide micros) {
  const Int ordinal = d.toordinal() + static_cast<std::int64_t>(detail::floor_div<detail::Wide>(micros, detail::kDay));
  if (ordinal < 1) throw_error<OverflowError>("date value out of range");
  return date::fromordinal(ordinal);
}
inline DateRef operator+(const DateRef& d, const DeltaRef& t) {
  if (auto* moment = dynamic_cast<datetime*>(d.get())) return datetime::from_position(moment->local_position() + t->micros(), moment->tzinfo());
  return shift(*d, t->micros());
}
inline DateRef operator+(const DeltaRef& t, const DateRef& d) { return d + t; }
inline DateRef operator-(const DateRef& d, const DeltaRef& t) {
  if (auto* moment = dynamic_cast<datetime*>(d.get())) return datetime::from_position(moment->local_position() - t->micros(), moment->tzinfo());
  return shift(*d, -(detail::floor_div<detail::Wide>(t->micros(), detail::kDay) * detail::kDay));
}
inline DeltaRef operator-(const DateRef& a, const DateRef& b) {
  const date &x = *a, &y = *b;
  if (typeid(x) != typeid(y))
    throw_type_error("unsupported operand type(s) for -: 'datetime." + type_name(a).to_std() + "' and 'datetime." + type_name(b).to_std() + "'");
  if (!x.zone() != !y.zone()) throw_type_error("can't subtract offset-naive and offset-aware datetimes");
  if (x.zone() == y.zone()) return timedelta::from_micros(x.local_position() - y.local_position());
  return timedelta::from_micros(x.position() - y.position());
}
inline DateTimeRef operator+(const DateTimeRef& d, const DeltaRef& t) { return datetime::from_position(d->local_position() + t->micros(), d->tzinfo()); }
inline DateTimeRef operator+(const DeltaRef& t, const DateTimeRef& d) { return d + t; }
inline DateTimeRef operator-(const DateTimeRef& d, const DeltaRef& t) { return datetime::from_position(d->local_position() - t->micros(), d->tzinfo()); }
inline DeltaRef operator-(const DateTimeRef& a, const DateTimeRef& b) { return DateRef(a) - DateRef(b); }

inline bool timedelta::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  const DeltaRef me = self(this);
  if (const DeltaRef d(detail::as<timedelta>(other)); d) {
    const DeltaRef &a = reflected ? d : me, &b = reflected ? me : d;
    if (op == BinOp::Add) result = a + b;
    else if (op == BinOp::Sub) result = a - b;
    else if (op == BinOp::TrueDiv) result = truediv(a, b);
    else if (op == BinOp::FloorDiv) result = floordiv(a, b);
    else if (op == BinOp::Mod) result = mod(a, b);
    else return false;
    return true;
  }
  if (detail::as<date>(other)) return op == BinOp::Add && other.object()->py_binop(op, me, !reflected, result);
  if (op == BinOp::Mul && other.is_int()) result = me * other.as_int();
  else if (op == BinOp::Mul && other.is_float()) result = me * other.as_float();
  else if (reflected) return false;
  else if (op == BinOp::TrueDiv && other.is_int()) result = truediv(me, other.as_int());
  else if (op == BinOp::TrueDiv && other.is_float()) result = truediv(me, other.as_float());
  else if (op == BinOp::FloorDiv && other.is_int()) result = floordiv(me, other.as_int());
  else return false;
  return true;
}
inline bool date::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  const DateRef me = self(this);
  if (const DeltaRef t(detail::as<timedelta>(other)); t) {
    if (op == BinOp::Add) result = me + t;
    else if (op == BinOp::Sub && !reflected) result = me - t;
    else return false;
    return true;
  }
  const DateRef d(detail::as<date>(other));
  if (!d || op != BinOp::Sub) return false;
  result = reflected ? d - me : me - d;
  return true;
}

// ---- Text ----------------------------------------------------------------------------------------------
namespace detail {
inline std::int64_t clock_micros(const Int& hour, const Int& minute, const Int& second, const Int& microsecond) {
  const std::int64_t h = to_int(hour, 0, 23, "hour must be in 0..23"), m = to_int(minute, 0, 59, "minute must be in 0..59"),
                     s = to_int(second, 0, 59, "second must be in 0..59"),
                     us = to_int(microsecond, 0, 999'999, "microsecond must be in 0..999999");
  return ((h * 60 + m) * 60 + s) * kSecond + us;
}

inline std::string clock_text(std::int64_t micros, std::string_view timespec) {
  char text[24];
  std::snprintf(text, sizeof text, "%02d:%02d:%02d.%06d", static_cast<int>(micros / (3600 * kSecond)),
                static_cast<int>(micros / (60 * kSecond) % 60), static_cast<int>(micros / kSecond % 60),
                static_cast<int>(micros % kSecond));
  const std::string full = text;
  if (timespec == "auto") return micros % kSecond ? full : full.substr(0, 8);
  if (timespec == "hours") return full.substr(0, 2);
  if (timespec == "minutes") return full.substr(0, 5);
  if (timespec == "seconds") return full.substr(0, 8);
  if (timespec == "milliseconds") return full.substr(0, 12);
  if (timespec == "microseconds") return full;
  throw_error<ValueError>("Unknown timespec value");
}

inline std::tm to_tm(int year, int month, int day, std::int64_t micros) {
  std::tm t{};
  t.tm_year = year - 1900;
  t.tm_mon = month - 1;
  t.tm_mday = day;
  t.tm_hour = static_cast<int>(micros / (3600 * kSecond));
  t.tm_min = static_cast<int>(micros / (60 * kSecond) % 60);
  t.tm_sec = static_cast<int>(micros / kSecond % 60);
  t.tm_yday = static_cast<int>(ordinal(year, month, day) - ordinal(year, 1, 1));
  t.tm_wday = static_cast<int>(ordinal(year, month, day) % 7);
  t.tm_isdst = -1;
  return t;
}
// %f, %z, %:z and %Z are Python's own; the last three are empty for naive values.
inline Str format_tm(const std::tm& t, std::int64_t micros, const Str& format, const date* zone = nullptr) {  // zone: whose
  std::string c_format;
  const std::string_view f = format.view();
  for (std::size_t i = 0; i < f.size(); ++i) {
    if (f[i] != '%' || i + 1 == f.size()) {
      c_format += f[i];
      continue;
    }
    const char code = f[++i];
    if (code == ':' && f.substr(i + 1).starts_with('z')) {
      if (zone) c_format += offset_text(zone->offset(zone->is_fold()));
      ++i;
    } else if (code == 'z' && zone) {
      c_format += offset_text(zone->offset(zone->is_fold()), "");
    } else if (code == 'Z' && zone) {
      for (const char c : zone->zone()->name_at(zone->local_position(), zone->is_fold()).to_std()) c_format += c == '%' ? "%%" : std::string(1, c);
    } else if (code == 'f') c_format += clock_text(micros, "microseconds").substr(9);
    else if (code != 'z' && code != 'Z') (c_format += '%') += code;
  }
  return py::time::detail::strftime(c_format.c_str(), t);
}

inline constexpr const char* kMonths[] = {"january", "february", "march",     "april",   "may",      "june",
                                          "july",    "august",   "september", "october", "november", "december"};
inline constexpr const char* kDays[] = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"};

class Scanner {
 public:
  explicit Scanner(std::string_view text) : text_(text) {}
  bool done() const { return at_ == text_.size(); }
  void advance(std::size_t n) { at_ += n; }
  std::string_view rest() const { return text_.substr(at_); }
  bool skip(char c) { return at_ < text_.size() && text_[at_] == c && ++at_; }
  bool skip_spaces() {
    while (at_ < text_.size() && std::isspace(static_cast<unsigned char>(text_[at_]))) ++at_;
    return true;
  }
  bool number(std::size_t min_digits, std::size_t max_digits, int& value, std::size_t* length = nullptr) {
    std::size_t n = 0;
    int result = 0;
    while (n < max_digits && at_ + n < text_.size() && std::isdigit(static_cast<unsigned char>(text_[at_ + n])))
      result = result * 10 + (text_[at_ + n++] - '0');
    if (n < min_digits) return false;
    at_ += n;
    value = result;
    if (length) *length = n;
    return true;
  }
  bool fraction(int& micros) {  // up to six digits
    std::size_t n = 0;
    if (!number(1, 6, micros, &n)) return false;
    for (; n < 6; ++n) micros *= 10;
    return true;
  }
  // A name, or its first three letters when `brief`.
  template <std::size_t N>
  bool name(const char* const (&names)[N], bool brief, int& index) {
    for (std::size_t i = 0; i < N; ++i) {
      const std::string_view name = std::string_view(names[i]).substr(0, brief ? 3 : std::string_view::npos);
      if (!std::ranges::equal(name, rest().substr(0, name.size()),
                              [](char a, char b) { return a == std::tolower(static_cast<unsigned char>(b)); })) continue;
      at_ += name.size();
      index = static_cast<int>(i);
      return true;
    }
    return false;
  }

 private:
  std::string_view text_;
  std::size_t at_ = 0;
};

struct Fields {
  int year = 1900, month = 1, day = 1, hour = 0, minute = 0, second = 0, micros = 0, yday = 0, pm = -1;
  std::optional<std::int64_t> offset = std::nullopt;
  std::string zone = "";
  TzRef tz() const { return offset ? TzRef(timezone::of(*offset, zone.empty() ? Str(None) : Str(zone))) : TzRef(None); }
};
inline bool scan_offset(Scanner& in, std::optional<std::int64_t>& offset) {  // %z
  const std::string_view text = in.rest();
  if (in.skip('Z')) return offset = 0, true;
  const bool negative = in.skip('-');
  int hours = 0, minutes = 0, seconds = 0, micros = 0;
  if ((!negative && !in.skip('+')) || !in.number(2, 2, hours)) return false;
  const bool colon = in.skip(':');
  if (!in.number(2, 2, minutes) || minutes > 59) return false;
  Scanner more = in;
  const bool second_colon = more.skip(':');
  if (more.number(2, 2, seconds) && seconds < 60) {
    if (colon && !second_colon)
      throw_error<ValueError>("Inconsistent use of : in " + std::string(text.substr(0, text.size() - more.rest().size())));
    if (!colon && second_colon)
      throw_error<ValueError>("invalid literal for int() with base 10: ':" + std::string(1, static_cast<char>('0' + seconds / 10)) + "'");
    in = more;
    if (more.skip('.') && more.fraction(micros)) in = more;
  } else {
    seconds = 0;
  }
  const std::int64_t size = ((hours * 60LL + minutes) * 60 + seconds) * kSecond + micros;
  offset = negative ? -size : size;
  return true;
}
inline bool scan(Scanner& in, std::string_view format, Fields& f) {
  int ignored = 0;
  for (std::size_t i = 0; i < format.size(); ++i) {
    const char c = format[i];
    if (std::isspace(static_cast<unsigned char>(c))) {
      in.skip_spaces();
      continue;
    }
    if (c != '%') {
      if (!in.skip(c)) return false;
      continue;
    }
    bool ok = false;
    switch (const char code = ++i < format.size() ? format[i] : '\0'; code) {
      case 'Y': ok = in.number(4, 4, f.year); break;
      case 'y':
        ok = in.number(2, 2, f.year);
        f.year += f.year < 69 ? 2000 : 1900;
        break;
      case 'm': ok = in.number(1, 2, f.month) && f.month >= 1 && f.month <= 12; break;
      case 'd': ok = in.number(1, 2, f.day) && f.day >= 1 && f.day <= 31; break;
      case 'H': ok = in.number(1, 2, f.hour) && f.hour < 24; break;
      case 'I': ok = in.number(1, 2, f.hour) && f.hour >= 1 && f.hour <= 12; break;
      case 'M': ok = in.number(1, 2, f.minute) && f.minute < 60; break;
      case 'S': ok = in.number(1, 2, f.second) && f.second < 62; break;
      case 'f': ok = in.fraction(f.micros); break;
      case 'j': ok = in.number(1, 3, f.yday) && f.yday >= 1 && f.yday <= 366; break;
      case 'B':
      case 'b':
        ok = in.name(kMonths, code == 'b', f.month);
        ++f.month;
        break;
      case 'A':
      case 'a': ok = in.name(kDays, code == 'a', ignored); break;
      case 'p': {
        static constexpr const char* kHalves[] = {"am", "pm"};
        ok = in.name(kHalves, false, f.pm);
        break;
      }
      case 'z': ok = scan_offset(in, f.offset); break;
      case 'Z': {
        ::tzset();
        std::vector<std::string> names = {"utc", "gmt", ::tzname[0], ::tzname[1]};
        std::ranges::sort(names, std::greater<>(), &std::string::size);
        for (const std::string& name : names) {
          const std::string_view given = in.rest().substr(0, name.size());
          ok = !name.empty() && std::ranges::equal(name, given, [](unsigned char a, unsigned char b) { return std::tolower(a) == std::tolower(b); });
          if (!ok) continue;
          f.zone = given;
          in.advance(name.size());
          break;
        }
        break;
      }
      case '%': ok = in.skip('%'); break;
      default: throw_error<ValueError>(std::string("'") + code + "' is a bad directive in format '" + std::string(format) + "'");
    }
    if (!ok) return false;
  }
  if (f.pm >= 0) f.hour = f.hour % 12 + 12 * f.pm;
  return true;
}
}  // namespace detail

inline Str date::strftime(const Str& format) const {
  return detail::format_tm(detail::to_tm(year_, month_, day_, micros_of_day()), micros_of_day(), format, zone() ? this : nullptr);
}
inline Str time::strftime(const Str& format) const { return detail::format_tm(detail::to_tm(1900, 1, 1, micros_), micros_, format); }
inline std::time_t datetime::moment() const {
  if (zone_) return static_cast<std::time_t>(detail::floor_div<detail::Wide>(position() - detail::Wide(detail::kEpochOrdinal) * detail::kDay, detail::kSecond));
  std::tm t = detail::to_tm(year_, month_, day_, micros_);
  const std::time_t at = std::mktime(&t);
  const std::time_t other = other_moment(at, detail::to_tm(year_, month_, day_, micros_));
  return fold_ ? std::max(at, other) : std::min(at, other);
}
inline Ref<timezone> datetime::system_zone(std::time_t at) {
  std::tm fields{};
  ::localtime_r(&at, &fields);
  return timezone::of(fields.tm_gmtoff * detail::kSecond, Str(static_cast<const char*>(fields.tm_zone)));
}
inline double datetime::timestamp() const {
  if (zone_) return static_cast<double>(position() - detail::Wide(detail::kEpochOrdinal) * detail::kDay) / 1e6;
  return static_cast<double>(moment()) + static_cast<double>(micros_ % detail::kSecond) / 1e6;
}
inline DateRef date::today() { return datetime::now()->date(); }
inline DateRef date::fromtimestamp(double timestamp) { return datetime::fromtimestamp(timestamp)->date(); }

// The formats of ISO 8601 that Python 3.13 reads.
namespace detail {
struct IsoText {
  std::string_view text;
  std::size_t at = 0;
  bool ok = true;

  char peek(std::size_t ahead = 0) const { return at + ahead < text.size() ? text[at + ahead] : '\0'; }
  static bool digit(char c) { return c >= '0' && c <= '9'; }
  int number(std::size_t digits) {
    int value = 0;
    for (std::size_t i = 0; i < digits; ++i, ++at) {
      if (!digit(peek())) return ok = false, 0;
      value = value * 10 + (peek() - '0');
    }
    return value;
  }
  bool skip(char c) { return peek() == c && c != '\0' && ++at; }
  bool done() const { return at == text.size(); }

  // YYYY-MM-DD, YYYYMMDD, YYYY-Www[-D] or YYYYWww[D]; maybe a day that does not exist.
  // Like CPython it does not look at what follows.
  std::array<int, 3> date() {
    const int year = number(4);
    const bool dashes = skip('-');
    if (skip('W')) {
      const int week = number(2);
      int day = 1;
      if (!done()) {
        ok = ok && skip('-') == dashes;
        day = number(1);
      }
      if (!ok || year < 1 || week < 1 || week > 53 || day < 1 || day > 7) return fail();
      const std::int64_t first = ordinal(year, 1, 1), monday = first - (first + 6) % 7 + ((first + 6) % 7 > 3 ? 7 : 0);
      const DateRef found = py::datetime::date::fromordinal(monday + (week - 1) * 7 + day - 1);
      if (week == 53 && found->isocalendar().at<1>() != 53) return fail();
      return {static_cast<int>(found->year().to_i64()), static_cast<int>(found->month().to_i64()), static_cast<int>(found->day().to_i64())};
    }
    const int month = number(2);
    ok = ok && skip('-') == dashes;
    const int day = number(2);
    if (!ok) return fail();
    return {year, month, day};
  }
  // HH[:MM[:SS[.ffffff]]] or HH[MM[SS[.ffffff]]], up to `end`.  Exactly as CPython's
  // parse_hh_mm_ss_ff: a separator before a zone may stand there without its number.
  // ok: well-formed.  Gives whether something is left over.
  bool clock(std::size_t end, std::array<int, 4>& parts) {
    bool colons = true;
    for (std::size_t i = 0; i < 3; ++i) {
      parts[i] = number(2);
      if (!ok) return false;
      const char c = peek();
      ++at;
      if (i == 0) colons = c == ':';
      if (at >= end) return c != '\0';
      if (colons && c == ':') {
        if (i == 2) return ok = false;
      } else if (c == '.' || c == ',') {
        break;
      } else if (!colons) {
        --at;
      } else {
        return ok = false;
      }
    }
    const std::size_t digits = std::min<std::size_t>(end - at, 6);
    parts[3] = number(digits);
    for (std::size_t i = digits; i < 6; ++i) parts[3] *= 10;
    while (digit(peek())) ++at;
    return !done() && text[at] != '\0';
  }

 private:
  std::array<int, 3> fail() { return ok = false, std::array<int, 3>{}; }
};

// Where the date ends in the text of a datetime.
inline std::size_t date_length(std::string_view s) {
  const auto digit = [&](std::size_t i) { return i < s.size() && IsoText::digit(s[i]); };
  if (s.size() == 7) return 7;
  if (s[4] == '-') {
    if (s[5] != 'W') return 10;
    if (s.size() > 8 && s[8] == '-') return s.size() == 9 ? 0 : s.size() > 10 && digit(10) ? 8 : 10;
    return 8;
  }
  if (s[4] != 'W') return 8;
  std::size_t i = 7;
  while (digit(i)) ++i;
  return i < 9 ? i : i % 2 == 0 ? 7 : 8;
}

// A clock with a zone; false if the text is not one.
inline bool iso_clock(std::string_view text, std::array<int, 4>& parts, TzRef& tz) {
  std::size_t sign = 0;
  while (sign < text.size() && text[sign] != '+' && text[sign] != '-' && text[sign] != 'Z') ++sign;
  IsoText in{text};
  const bool more = in.clock(sign, parts);
  if (!in.ok) return false;
  if (sign == text.size()) return !more;
  if (text[sign] == 'Z') return tz = timezone::utc(), sign + 1 == text.size();
  std::array<int, 4> offset{};
  in = IsoText{text, sign + 1};
  if (in.clock(text.size(), offset) || !in.ok) return false;
  const std::int64_t seconds = (offset[0] * 60LL + offset[1]) * 60 + offset[2], size = seconds * kSecond + offset[3];
  tz = seconds == 0 ? timezone::utc() : timezone::of(text[sign] == '-' ? -size : size);  // CPython forgets the fraction
  return true;
}
}  // namespace detail

inline DateRef date::fromisoformat(const Str& s) {
  detail::IsoText in{s.view()};
  const std::size_t n = in.text.size();
  const auto day = in.date();
  if (!in.ok || (n != 7 && n != 8 && n != 10)) throw_error<ValueError>("Invalid isoformat string: " + repr(s).to_std());
  return make<date>(day[0], day[1], day[2]);
}
inline DateTimeRef datetime::fromisoformat(const Str& s) {
  const std::string_view text = s.view();
  const auto fail = [&] { throw_error<ValueError>("Invalid isoformat string: " + repr(s).to_std()); };
  const std::size_t end = text.size() < 7 ? 0 : std::min(detail::date_length(text), text.size());
  detail::IsoText in{text.substr(0, end)};
  const auto day = in.date();
  if (!in.ok || end == 0) fail();
  std::size_t at = end;  // one character, whatever it is, separates the date from the time
  if (at < text.size()) ++at;
  while (at < text.size() && (static_cast<unsigned char>(text[at]) & 0xC0U) == 0x80U) ++at;
  std::array<int, 4> clock{};
  TzRef tz = None;
  if (end < text.size() && !detail::iso_clock(text.substr(at), clock, tz)) fail();
  return make<datetime>(day[0], day[1], day[2], clock[0], clock[1], clock[2], clock[3], tz);
}
inline TimeRef time::fromisoformat(const Str& s) {
  std::string_view text = s.view();
  if (text.starts_with('T')) text.remove_prefix(1);
  std::array<int, 4> clock{};
  TzRef tz = None;
  if (!detail::iso_clock(text, clock, tz)) throw_error<ValueError>("Invalid isoformat string: " + repr(s).to_std());
  if (tz) throw_error<NotImplementedError>("a time with a time zone is not supported: " + repr(s).to_std());
  return make<time>(clock[0], clock[1], clock[2], clock[3]);
}
inline DateTimeRef datetime::strptime(const Str& s, const Str& format) {
  detail::Scanner in(s.view());
  detail::Fields f;
  if (!detail::scan(in, format.view(), f))
    throw_error<ValueError>("time data " + repr(s).to_std() + " does not match format " + repr(format).to_std());
  if (!in.done()) throw_error<ValueError>("unconverted data remains: " + std::string(in.rest()));
  if (f.yday > 0) {
    const DateRef day = py::datetime::date::fromordinal(detail::ordinal(f.year, 1, 1) + f.yday - 1);
    return make<datetime>(f.year, day->month(), day->day(), f.hour, f.minute, f.second, f.micros, f.tz());
  }
  return make<datetime>(f.year, f.month, f.day, f.hour, f.minute, f.second, f.micros, f.tz());
}

}  // namespace py::datetime
