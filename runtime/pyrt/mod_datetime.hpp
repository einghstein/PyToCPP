// Python's `datetime` module: naive date, time, datetime and timedelta.
#pragma once

#include "mod_time.hpp"

namespace py::datetime {

class timedelta;
class date;
class time;
class datetime;
// `date` and `time` are also method names of datetime; these names are not.
using DateRef = Ref<date>;
using TimeRef = Ref<time>;
using DateTimeRef = Ref<datetime>;
using DeltaRef = Ref<timedelta>;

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

  Str py_type_name() override { return "date"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "datetime"; }
  Str py_repr() override { return fmt("datetime.date({}, {}, {})", year_, month_, day_); }
  Str py_str() override { return date_text(); }
  Str py_format(const Str& spec) override { return truthy(spec) ? strftime(spec) : py_str(); }
  Int py_hash() override { return hash(Tuple<Int, Int>(toordinal(), micros_of_day())); }
  bool py_eq(const Any& other) override {
    const auto* d = detail::as<date>(other);
    return d && typeid(*d) == typeid(*this) && position() == d->position();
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
    if (name == "isoformat" && args.pos.empty()) return py_str_iso();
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

  // Microseconds since the day before 0001-01-01.
  detail::Wide position() const { return static_cast<detail::Wide>(detail::ordinal(year_, month_, day_)) * detail::kDay + micros_of_day(); }

 protected:
  static Int or_else(const Any& value, int otherwise) { return value.is_none() ? Int(otherwise) : cast<Int>(value); }
  std::string date_text() const {
    char text[16];
    std::snprintf(text, sizeof text, "%04u-%02u-%02u", static_cast<unsigned>(year_) % 10000U, static_cast<unsigned>(month_) % 100U,
                  static_cast<unsigned>(day_) % 100U);
    return text;
  }
  virtual Str py_str_iso() { return date_text(); }
  int compare(const Any& other, const char* op) const {
    const auto* d = detail::as<date>(other);
    if (!d || typeid(*d) != typeid(*this))
      throw_type_error(std::string("'") + op + "' not supported between instances of 'datetime." +
                       const_cast<date*>(this)->py_type_name().to_std() + "' and '" + (d ? "datetime." : "") +
                       type_name_std(other) + "'");
    return position() < d->position() ? -1 : position() > d->position();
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

  Int hour() const { return micros_ / (3600 * detail::kSecond); }
  Int minute() const { return micros_ / (60 * detail::kSecond) % 60; }
  Int second() const { return micros_ / detail::kSecond % 60; }
  Int microsecond() const { return micros_ % detail::kSecond; }
  std::int64_t micros_of_day() const { return micros_; }
  Str isoformat() const { return detail::clock_text(micros_, "auto"); }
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

 private:
  std::int64_t micros_;
};

// ---- datetime -------------------------------------------------------------------------------------
class datetime : public date {
 public:
  datetime(const Int& year, const Int& month, const Int& day, const Int& hour = 0, const Int& minute = 0,
           const Int& second = 0, const Int& microsecond = 0)
      : py::datetime::date(year, month, day), micros_(detail::clock_micros(hour, minute, second, microsecond)) {}

  static DateTimeRef min() { return make<datetime>(1, 1, 1); }
  static DateTimeRef max() { return make<datetime>(9999, 12, 31, 23, 59, 59, 999'999); }
  static DeltaRef resolution() { return timedelta::resolution(); }
  static DateTimeRef from_position(detail::Wide micros) {
    const DateRef day = fromordinal_date(static_cast<std::int64_t>(detail::floor_div<detail::Wide>(micros, detail::kDay)));
    DateTimeRef d = make<datetime>(day->year(), day->month(), day->day());
    d->micros_ = static_cast<std::int64_t>(detail::floor_mod<detail::Wide>(micros, detail::kDay));
    return d;
  }
  static DateTimeRef from_tm(const std::tm& t, std::int64_t micros = 0) {
    return make<datetime>(t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, std::min(t.tm_sec, 59), micros);
  }
  static DateTimeRef now() { return from_clock(false); }
  static DateTimeRef today() { return now(); }
  static DateTimeRef utcnow() { return from_clock(true); }
  static DateTimeRef fromtimestamp(double timestamp) {
    double whole = std::floor(timestamp);
    auto micros = static_cast<std::int64_t>(std::nearbyint((timestamp - whole) * 1e6));
    if (micros == detail::kSecond) {
      whole += 1;
      micros = 0;
    }
    const auto t = static_cast<std::time_t>(whole);
    std::tm fields{};
    ::localtime_r(&t, &fields);
    return from_tm(fields, micros);
  }
  static DateTimeRef fromordinal(const Int& ordinal) {
    const DateRef d = fromordinal_date(ordinal);
    return make<datetime>(d->year(), d->month(), d->day());
  }
  static DateTimeRef fromisoformat(const Str& s);
  static DateTimeRef strptime(const Str& s, const Str& format);
  static DateTimeRef combine(const DateRef& day, const TimeRef& clock) {
    return make<datetime>(day->year(), day->month(), day->day(), clock->hour(), clock->minute(), clock->second(), clock->microsecond());
  }

  Int hour() const { return micros_ / (3600 * detail::kSecond); }
  Int minute() const { return micros_ / (60 * detail::kSecond) % 60; }
  Int second() const { return micros_ / detail::kSecond % 60; }
  Int microsecond() const { return micros_ % detail::kSecond; }
  std::int64_t micros_of_day() const override { return micros_; }
  DateRef date() const { return make<py::datetime::date>(year_, month_, day_); }
  TimeRef time() const { return make<py::datetime::time>(hour(), minute(), second(), microsecond()); }
  double timestamp() const;
  DateTimeRef replace(const Any& year = None, const Any& month = None, const Any& day = None, const Any& hour = None,
                      const Any& minute = None, const Any& second = None, const Any& microsecond = None) const {
    const auto part = [](const Any& value, const Int& otherwise) { return value.is_none() ? otherwise : cast<Int>(value); };
    return make<datetime>(or_else(year, year_), or_else(month, month_), or_else(day, day_), part(hour, this->hour()),
                          part(minute, this->minute()), part(second, this->second()), part(microsecond, this->microsecond()));
  }
  Str isoformat(const Str& sep = "T", const Str& timespec = "auto") const {
    return date_text() + sep.to_std() + detail::clock_text(micros_, timespec.view());
  }

  Str py_type_name() override { return "datetime"; }
  Str py_str() override { return isoformat(" "); }
  Str py_repr() override {
    std::string text = fmt("datetime.datetime({}, {}, {}, {}, {}", year_, month_, day_, hour(), minute()).to_std();
    if (second() != 0 || microsecond() != 0) text += ", " + str(second()).to_std();
    if (microsecond() != 0) text += ", " + str(microsecond()).to_std();
    return text + ")";
  }
  Any py_getattr(std::string_view name) override {
    if (name == "hour") return hour();
    if (name == "minute") return minute();
    if (name == "second") return second();
    if (name == "microsecond") return microsecond();
    return py::datetime::date::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "timestamp" && args.pos.empty()) return timestamp();
    if (name == "replace") {
      const BoundArgs a(name, args, {"year", "month", "day", "hour", "minute", "second", "microsecond"}, 0);
      return Any(replace(a[0], a[1], a[2], a[3], a[4], a[5], a[6]));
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
    return from_tm(fields, t.tv_nsec / 1000);
  }
  Str py_str_iso() override { return isoformat(); }

  std::int64_t micros_ = 0;
};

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
  if (b->micros() == 0) throw_error<ZeroDivisionError>("integer division or modulo by zero");
  return timedelta::from_micros(detail::floor_mod(a->micros(), b->micros()));
}

inline DateRef shift(const date& d, detail::Wide micros) {
  const Int ordinal = d.toordinal() + static_cast<std::int64_t>(detail::floor_div<detail::Wide>(micros, detail::kDay));
  if (ordinal < 1) throw_error<OverflowError>("date value out of range");
  return date::fromordinal(ordinal);
}
inline DateRef operator+(const DateRef& d, const DeltaRef& t) {
  if (auto* moment = dynamic_cast<datetime*>(d.get())) return datetime::from_position(moment->position() + t->micros());
  return shift(*d, t->micros());
}
inline DateRef operator+(const DeltaRef& t, const DateRef& d) { return d + t; }
inline DateRef operator-(const DateRef& d, const DeltaRef& t) {
  if (auto* moment = dynamic_cast<datetime*>(d.get())) return datetime::from_position(moment->position() - t->micros());
  return shift(*d, -(detail::floor_div<detail::Wide>(t->micros(), detail::kDay) * detail::kDay));
}
inline DeltaRef operator-(const DateRef& a, const DateRef& b) {
  const date &x = *a, &y = *b;
  if (typeid(x) != typeid(y))
    throw_type_error("unsupported operand type(s) for -: 'datetime." + type_name(a).to_std() + "' and 'datetime." + type_name(b).to_std() + "'");
  return timedelta::from_micros(a->position() - b->position());
}
inline DateTimeRef operator+(const DateTimeRef& d, const DeltaRef& t) { return datetime::from_position(d->position() + t->micros()); }
inline DateTimeRef operator+(const DeltaRef& t, const DateTimeRef& d) { return d + t; }
inline DateTimeRef operator-(const DateTimeRef& d, const DeltaRef& t) { return datetime::from_position(d->position() - t->micros()); }
inline DeltaRef operator-(const DateTimeRef& a, const DateTimeRef& b) { return timedelta::from_micros(a->position() - b->position()); }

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
// %f, and the empty %z and %Z of naive values, are Python's own.
inline Str format_tm(const std::tm& t, std::int64_t micros, const Str& format) {
  std::string c_format;
  const std::string_view f = format.view();
  for (std::size_t i = 0; i < f.size(); ++i) {
    if (f[i] != '%' || i + 1 == f.size()) {
      c_format += f[i];
      continue;
    }
    const char code = f[++i];
    if (code == 'f') c_format += clock_text(micros, "microseconds").substr(9);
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
};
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
  return detail::format_tm(detail::to_tm(year_, month_, day_, micros_of_day()), micros_of_day(), format);
}
inline Str time::strftime(const Str& format) const { return detail::format_tm(detail::to_tm(1900, 1, 1, micros_), micros_, format); }
inline double datetime::timestamp() const {
  std::tm t = detail::to_tm(year_, month_, day_, micros_);
  return static_cast<double>(std::mktime(&t)) + static_cast<double>(micros_ % detail::kSecond) / 1e6;
}
inline DateRef date::today() { return datetime::now()->date(); }
inline DateRef date::fromtimestamp(double timestamp) { return datetime::fromtimestamp(timestamp)->date(); }

inline DateRef date::fromisoformat(const Str& s) {
  detail::Scanner in(s.view());
  detail::Fields f;
  if (!detail::scan(in, "%Y-%m-%d", f) || !in.done() || s.size() != 10)
    throw_error<ValueError>("Invalid isoformat string: " + repr(s).to_std());
  return make<date>(f.year, f.month, f.day);
}
inline DateTimeRef datetime::fromisoformat(const Str& s) {
  detail::Scanner in(s.view());
  detail::Fields f;
  const auto two = [&](int& value) { return in.number(2, 2, value); };
  bool ok = in.number(4, 4, f.year) && in.skip('-') && two(f.month) && in.skip('-') && two(f.day);
  if (ok && !in.done()) {  // any one character, then HH[:MM[:SS[.ffffff]]]
    const char separator = in.rest()[0];
    ok = in.skip(separator) && two(f.hour);
    if (ok && in.skip(':')) ok = two(f.minute);
    if (ok && in.skip(':')) ok = two(f.second);
    if (ok && in.skip('.')) ok = in.fraction(f.micros);
  }
  if (!ok || !in.done()) throw_error<ValueError>("Invalid isoformat string: " + repr(s).to_std());
  return make<datetime>(f.year, f.month, f.day, f.hour, f.minute, f.second, f.micros);
}
inline DateTimeRef datetime::strptime(const Str& s, const Str& format) {
  detail::Scanner in(s.view());
  detail::Fields f;
  if (!detail::scan(in, format.view(), f))
    throw_error<ValueError>("time data " + repr(s).to_std() + " does not match format " + repr(format).to_std());
  if (!in.done()) throw_error<ValueError>("unconverted data remains: " + std::string(in.rest()));
  if (f.yday > 0) {
    const DateRef day = py::datetime::date::fromordinal(detail::ordinal(f.year, 1, 1) + f.yday - 1);
    return make<datetime>(f.year, day->month(), day->day(), f.hour, f.minute, f.second, f.micros);
  }
  return make<datetime>(f.year, f.month, f.day, f.hour, f.minute, f.second, f.micros);
}

}  // namespace py::datetime
