// matplotlib, part 2: arguments, axes with their ticks, and figures.
#pragma once

#include <functional>
#include <memory>
#include <set>

#include "mod_matplotlib_canvas.hpp"

namespace py::mpl {
template <class E = ValueError>
[[noreturn, gnu::cold]] void fail(const std::string& m) { throw_error<E>(m); }

// ---- Arguments ----------------------------------------------------------------------------------------
// Any value of the program, read into a plain tree: numbers, texts, lists.
struct Arg {
  enum Kind : char { None, Bool, Num, Text, List, Object } kind = None;
  double n = 0;
  std::string s;
  std::vector<double> nums;                                 // a list of numbers only...
  std::vector<Arg> items;                                   // ...or of anything
  Any obj;
  bool none() const { return kind == None; }
  bool text() const { return kind == Text; }
  bool list() const { return kind == List; }
  bool number() const { return kind == Num || kind == Bool; }
  std::size_t size() const { return nums.empty() ? items.size() : nums.size(); }
  static Arg of(double v) { Arg a; return a.kind = Num, a.n = v, a; }
  static Arg of(const std::string& v) { Arg a; return a.kind = Text, a.s = v, a; }
  Arg at(std::size_t i) const { return nums.empty() ? items.at(i) : of(nums.at(i)); }
  void push(Arg a) {
    if (a.kind == Num && items.empty()) return nums.push_back(a.n);
    if (!nums.empty()) { for (double v : nums) items.push_back(of(v)); nums.clear(); }
    items.push_back(std::move(a));
  }
};
inline Arg read(const Any& x) {
  Arg a;
  if (x.is_none()) return a;
  if (x.is_bool()) return a.kind = Arg::Bool, a.n = x.as_bool(), a;
  if (x.is_int() || x.is_float()) return Arg::of(float_(x));
  if (x.is_str()) return Arg::of(x.as_str().to_std());
  const std::string type = type_name(x).to_std();
  static const std::set<std::string> scalars = {"float64", "float32", "int64", "int32", "int16", "int8", "uint8", "uint16", "uint32", "uint64", "Fraction", "Decimal"};
  if (scalars.contains(type)) return Arg::of(x.object()->py_float());
  if (type == "bool") return a.kind = Arg::Bool, a.n = truthy(x), a;
  static const std::set<std::string> lists = {"list", "tuple", "ndarray", "range", "deque", "dict_keys", "dict_values", "array", "set", "frozenset", "dict"};
  if (lists.contains(type)) {
    a.kind = Arg::List;
    if (type == "dict") a.obj = x;
    for (Any item : x) a.push(read(item));
    return a;
  }
  return a.kind = Arg::Object, a.obj = x, a;
}
template <class X>
Arg read(const X& x) {
  if constexpr (std::same_as<X, bool>) { Arg a; return a.kind = Arg::Bool, a.n = x, a; }
  else if constexpr (Number<X>) return Arg::of(float_(x));
  else if constexpr (std::same_as<X, py::List<double>> || std::same_as<X, py::List<Int>>) {
    if (is_none(x)) return {};
    Arg a;
    a.kind = Arg::List;
    a.nums.reserve(x.size());
    for (const auto& v : x) a.nums.push_back(float_(v));
    return a;
  } else return read(Any(x));
}
template <class X>
std::vector<Arg> read_all(const X& xs) {
  std::vector<Arg> out;
  for (const auto& x : xs) out.push_back(read(x));
  return out;
}
using Args_ = std::vector<Arg>;
using KwArg = Dict<Str, Any>;

// The arguments of one call by name.  Each is taken once; end() complains about the rest.
class Call {
 public:
  std::string name;
  Call(std::string name, const Args_& args, const KwArg& kw, std::initializer_list<const char*> names = {}) : name(std::move(name)) {
    if (args.size() > names.size()) fail<TypeError>(this->name + "() takes at most " + std::to_string(names.size()) + " positional arguments, or PyToCPP's matplotlib does not support the rest");
    std::size_t i = 0;
    for (const char* n : names) { if (i >= args.size()) break; have_[n] = args[i++]; }
    if (is_none(kw)) return;
    static const std::map<std::string, std::string> alias = {{"lw", "linewidth"}, {"linewidths", "linewidth"}, {"ls", "linestyle"}, {"linestyles", "linestyle"}, {"c", "color"}, {"colors", "color"},
        {"ms", "markersize"}, {"mfc", "markerfacecolor"}, {"mec", "markeredgecolor"}, {"mew", "markeredgewidth"}, {"ha", "horizontalalignment"}, {"va", "verticalalignment"},
        {"fc", "facecolor"}, {"facecolors", "facecolor"}, {"ec", "edgecolor"}, {"edgecolors", "edgecolor"}, {"size", "fontsize"}, {"weight", "fontweight"}, {"family", "fontfamily"}, {"style", "fontstyle"}};
    for (const auto& [key, value] : kw.items()) {
      std::string k = key.to_std();
      if (auto it = alias.find(k); it != alias.end() && !(k == "c" && this->name == "scatter") && !(k == "colors" && this->name != "vlines" && this->name != "hlines")) k = it->second;
      if (have_.contains(k)) fail<TypeError>(this->name + "() got multiple values for argument '" + k + "'");
      have_[k] = read(value);
    }
  }
  bool has(const std::string& k) const { auto it = have_.find(k); return it != have_.end() && !it->second.none(); }
  Arg take(const std::string& k) {
    auto it = have_.find(k);
    if (it == have_.end()) return {};
    Arg a = std::move(it->second);
    return have_.erase(it), a;
  }
  Arg need(const std::string& k) {
    if (!have_.contains(k)) fail<TypeError>(name + "() missing 1 required positional argument: '" + k + "'");
    return take(k);
  }
  double num(const std::string& k, double otherwise) {
    const Arg a = take(k);
    if (a.none()) return otherwise;
    if (!a.number()) fail<TypeError>(name + "(): " + k + " must be a number");
    return a.n;
  }
  bool flag(const std::string& k, bool otherwise) { const Arg a = take(k); return a.none() ? otherwise : a.text() ? !a.s.empty() : a.n != 0; }
  std::string str(const std::string& k, const std::string& otherwise) {
    const Arg a = take(k);
    if (a.none()) return otherwise;
    if (!a.text()) fail<TypeError>(name + "(): " + k + " must be a str");
    return a.s;
  }
  // An option that has no effect here: only the values that change nothing are accepted.
  void only(const std::string& k, std::initializer_list<const char*> fine) {
    const Arg a = take(k);
    if (a.none()) return;
    const std::string v = a.text() ? a.s : a.kind == Arg::Bool ? (a.n != 0 ? "True" : "False") : "this value";
    for (const char* f : fine) if (v == f) return;
    fail(name + "(): PyToCPP's matplotlib does not support " + k + "=" + v);
  }
  void set(const std::string& k, Arg a) { have_[k] = std::move(a); }
  void end() {
    for (const auto& [k, v] : have_)
      if (!v.none()) fail<AttributeError>(name + "() got an unexpected keyword argument '" + k + "', or PyToCPP's matplotlib does not support it");
  }

 private:
  std::map<std::string, Arg> have_;
};

// ---- Settings, colors, styles ------------------------------------------------------------------------------
struct Settings {
  double width = 6.4, height = 4.8, dpi = 100, save_dpi = 0, font = 10, line = 1.5, marker = 6;
  double title = 0, label = 0, xtick = 0, ytick = 0, legend = 0, figure_title = 0;   // 0: relative to font
  bool grid = false, top = true, right = true;
  double grid_alpha = 1;
  std::vector<Color> cycle;
  Settings() { for (unsigned v : {0x1f77b4u, 0xff7f0eu, 0x2ca02cu, 0xd62728u, 0x9467bdu, 0x8c564bu, 0xe377c2u, 0x7f7f7fu, 0xbcbd22u, 0x17becfu}) cycle.push_back(Color::hex(v)); }
};
inline Settings& settings() { static Settings s; return s; }

inline bool parse_color(const Arg& a, Color& c) {
  if (a.list()) {
    if (a.nums.size() != 3 && a.nums.size() != 4) return false;
    for (double v : a.nums) if (!(v >= 0 && v <= 1)) fail("RGBA values should be within 0-1 range");
    return c = {a.nums[0], a.nums[1], a.nums[2], a.nums.size() == 4 ? a.nums[3] : 1}, true;
  }
  if (!a.text()) return false;
  std::string s = a.s;
  if (s == "none" || s == "None") return c = {0, 0, 0, 0}, true;
  static const std::map<std::string, unsigned> own = {{"b", 0x0000ff}, {"g", 0x008000}, {"r", 0xff0000}, {"c", 0x00bfbf}, {"m", 0xbf00bf}, {"y", 0xbfbf00}, {"k", 0}, {"w", 0xffffff},
      {"tab:blue", 0x1f77b4}, {"tab:orange", 0xff7f0e}, {"tab:green", 0x2ca02c}, {"tab:red", 0xd62728}, {"tab:purple", 0x9467bd}, {"tab:brown", 0x8c564b}, {"tab:pink", 0xe377c2},
      {"tab:gray", 0x7f7f7f}, {"tab:grey", 0x7f7f7f}, {"tab:olive", 0xbcbd22}, {"tab:cyan", 0x17becf}};
  if (auto it = own.find(s); it != own.end()) return c = Color::hex(it->second), true;
  if (s.size() > 1 && s[0] == 'C' && s.find_first_not_of("0123456789", 1) == std::string::npos) return c = settings().cycle[std::stoul(s.substr(1)) % settings().cycle.size()], true;
  if (s[0] == '#' && s.find_first_not_of("0123456789abcdefABCDEF", 1) == std::string::npos) {
    std::string h = s.substr(1);
    if (h.size() == 3 || h.size() == 4) { std::string d; for (char x : h) d += x, d += x; h = d; }
    if (h.size() != 6 && h.size() != 8) return false;
    c = Color::hex(unsigned(std::stoul(h.substr(0, 6), nullptr, 16)));
    if (h.size() == 8) c.a = double(std::stoul(h.substr(6), nullptr, 16)) / 255;
    return true;
  }
  for (const auto& n : data::kColors) if (s == n.name) return c = Color::hex(n.rgb), true;
  char* end = nullptr;
  const double v = std::strtod(s.c_str(), &end);
  if (!s.empty() && !*end && v >= 0 && v <= 1) return c = {v, v, v, 1}, true;
  return false;
}
inline Color color_of(const Arg& a) {
  Color c;
  if (!parse_color(a, c)) fail(a.text() ? "'" + a.s + "' is not a valid color value, or PyToCPP's matplotlib does not know it" : "Invalid RGBA argument");
  return c;
}
inline Color faded(Color c, double alpha) { return alpha >= 0 && c.a > 0 ? (c.a = alpha, c) : c; }
inline Color color_in(const std::string& name, double t) {    // of a colormap, t from 0 to 1
  std::string base = name;
  const bool back = base.size() > 2 && base.ends_with("_r");
  if (back) base.resize(base.size() - 2);
  if (base == "grey") base = "gray";
  for (const auto& m : data::kMaps) {
    if (base != m.name) continue;
    if (std::isnan(t)) return {0, 0, 0, 0};
    int i = std::clamp(static_cast<int>(t * 256), 0, 255);
    if (back) i = 255 - i;
    return Color::hex(unsigned(std::stoul(std::string(m.rgb + i * 6, 6), nullptr, 16)));
  }
  fail("'" + name + "' is not a valid value for cmap, or PyToCPP's matplotlib does not have it");
}
inline std::vector<double> dashes_of(const Arg& a, bool& visible) {   // in widths of the line
  visible = true;
  if (a.none()) return {};
  if (a.list() && a.items.size() == 2 && a.items[1].list()) return a.items[1].nums;
  const std::string& s = a.s;
  if (s == "-" || s == "solid") return {};
  if (s == "--" || s == "dashed") return {3.7, 1.6};
  if (s == "-." || s == "dashdot") return {6.4, 1.6, 1, 1.6};
  if (s == ":" || s == "dotted") return {1, 1.65};
  if (s.empty() || s == " " || s == "None" || s == "none") return visible = false, std::vector<double>{};
  fail("'" + s + "' is not a valid value for ls; supported values are '-', '--', '-.', ':', 'None', ' ', '', 'solid', 'dashed', 'dashdot', 'dotted'");
}
inline double font_size(const Arg& a, double otherwise) {
  if (a.none()) return otherwise;
  if (a.number()) return a.n;
  static const std::map<std::string, double> names = {{"xx-small", 0.579}, {"x-small", 0.694}, {"small", 0.833}, {"medium", 1}, {"large", 1.2}, {"x-large", 1.44}, {"xx-large", 1.728}};
  if (auto it = names.find(a.s); it != names.end()) return it->second * settings().font;
  fail("PyToCPP: the font size '" + a.s + "' is not known");
}
inline void text_style(Call& c, TextStyle& t) {
  t.size = font_size(c.take("fontsize"), t.size);
  if (const Arg a = c.take("color"); !a.none()) t.color = color_of(a);
  if (const Arg a = c.take("alpha"); !a.none()) t.color = faded(t.color, a.n);
  if (const Arg a = c.take("fontweight"); !a.none()) {
    if (a.s == "bold" || a.s == "heavy" || a.s == "semibold" || (a.number() && a.n >= 600)) t.face = Face::Bold;
    else t.face = Face::Regular;
  }
  if (const Arg a = c.take("fontstyle"); a.s == "italic" || a.s == "oblique") t.face = Face::Oblique;
  if (const Arg a = c.take("fontfamily"); !a.none() && a.s != "sans-serif" && a.s != "DejaVu Sans") fail("PyToCPP's matplotlib has only the font DejaVu Sans, not '" + a.s + "'");
  if (const Arg a = c.take("rotation"); !a.none()) t.rotation = a.text() ? (a.s == "vertical" ? 90 : 0) : a.n;
  t.ha = c.str("horizontalalignment", t.ha), t.va = c.str("verticalalignment", t.va);
  if (c.str("rotation_mode", "") == "anchor") t.anchor = true;
}
inline Path marker_path(const std::string& m, double size, bool& filled) {   // around the origin
  const double r = size / 2;
  filled = true;
  const auto poly = [](std::initializer_list<Pt> pts, double k) { Path p; for (Pt q : pts) p.line(q.x * k, q.y * k); p.close(); return p; };
  const auto regular = [&](int n, double inner, double turn) {
    Path p;
    for (int i = 0; i < (inner > 0 ? 2 * n : n); ++i) {
      const double t = M_PI / 2 + turn + M_PI * (inner > 0 ? 1 : 2) * i / n, q = inner > 0 && i % 2 ? r * inner : r;
      p.line(q * std::cos(t), q * std::sin(t));
    }
    p.close();
    return p;
  };
  if (m == "o") return Path::circle({}, r);
  if (m == ".") return Path::circle({}, r / 2);
  if (m == ",") return Path::rect(-0.5, -0.5, 0.5, 0.5);
  if (m == "s") return Path::rect(-r, -r, r, r);
  if (m == "^") return poly({{0, 1}, {-1, -1}, {1, -1}}, r);
  if (m == "v") return poly({{0, -1}, {1, 1}, {-1, 1}}, r);
  if (m == "<") return poly({{-1, 0}, {1, -1}, {1, 1}}, r);
  if (m == ">") return poly({{1, 0}, {-1, 1}, {-1, -1}}, r);
  if (m == "D") return poly({{0, -M_SQRT2}, {M_SQRT2, 0}, {0, M_SQRT2}, {-M_SQRT2, 0}}, r);
  if (m == "d") return poly({{0, -M_SQRT2}, {M_SQRT2 * .6, 0}, {0, M_SQRT2}, {-M_SQRT2 * .6, 0}}, r);
  if (m == "*") return regular(5, 0.381966, 0);
  if (m == "p") return regular(5, 0, 0);
  if (m == "h") return regular(6, 0, 0);
  if (m == "H") return regular(6, 0, M_PI / 6);
  if (m == "8") return regular(8, 0, M_PI / 8);
  if (m == "P") return poly({{-1, -3}, {1, -3}, {1, -1}, {3, -1}, {3, 1}, {1, 1}, {1, 3}, {-1, 3}, {-1, 1}, {-3, 1}, {-3, -1}, {-1, -1}}, r / 3);
  if (m == "X") return poly({{-1, -2}, {0, -1}, {1, -2}, {2, -1}, {1, 0}, {2, 1}, {1, 2}, {0, 1}, {-1, 2}, {-2, 1}, {-1, 0}, {-2, -1}}, r / 2);
  filled = false;
  Path p;
  if (m == "+") return p.move(-r, 0), p.line(r, 0), p.move(0, -r), p.line(0, r), p;
  if (m == "x") return p.move(-r, -r), p.line(r, r), p.move(-r, r), p.line(r, -r), p;
  if (m == "|") return p.move(0, -r), p.line(0, r), p;
  if (m == "_") return p.move(-r, 0), p.line(r, 0), p;
  if (m.empty() || m == "None" || m == "none" || m == " ") return p;
  fail("Unrecognized marker style '" + m + "', or PyToCPP's matplotlib does not have it");
}

// ---- What is drawn in axes ----------------------------------------------------------------------------------
class Axes;
class Figure;
struct Shape {                                              // a closed or open path in data coordinates
  Path path;
  Color fill{0, 0, 0, 0}, edge{0, 0, 0, 0};
};
class Artist final : public Object {
 public:
  enum Kind : char { Line, Shapes, Points, Words, Picture_ } kind = Line;
  Axes* axes = nullptr;
  std::string label;
  double z = 2, width = 1.5, alpha = -1;
  bool visible = true, clipped = true;
  char across = 0;                                          // 'x': x goes over the axes from 0 to 1 (axhline); 'y'; 'b': both; 'f': the figure
  std::vector<double> x, y;
  Color color, edge, face;                                  // edge and face: of markers
  bool edge_auto = true, face_auto = true, drawn = true;    // drawn: the line itself, not only markers
  std::vector<double> dash;
  std::string marker;
  double size = 6, edge_width = 1;
  Cap cap = Cap::Square;
  std::vector<Shape> shapes;
  std::vector<double> sizes, sticky_x, sticky_y;
  std::vector<Color> colors, edges;
  std::string text, map = "viridis";
  TextStyle style;
  bool boxed = false, arrow = false;
  Color box_face, box_edge, arrow_color;
  double error = 0;                                         // of a bar: how far its error bar reaches past the end
  double box_pad = 0.3, tx = 0, ty = 0, points_x = 0, points_y = 0, arrow_width = 1, thick = 4, head_width = 12, head_length = 12, shrink = 0;
  bool box_round = false, arrow_head = true;
  std::string arrow_style = "->";
  std::vector<double> values;                               // for a colormap
  int rows = 0, columns = 0;
  double low = 0, high = 1, extent[4] = {};
  bool origin_top = true, log_norm = false;
  Picture picture;
  bool rgb = false, limits = true, container = false;     // container: bars and error bars come last in a legend

  Str py_type_name() override { return kind == Line ? "Line2D" : kind == Words ? "Text" : kind == Picture_ ? "AxesImage" : kind == Points ? "PathCollection" : "Patch"; }
  Str get_label() const { return label; }
  void set(const KwArg& kw);
  void set_label(const Any& v) { label = str(v).to_std(); }
  void set_visible(bool v) { visible = v; }
  void set_alpha(const Any& v) { alpha = v.is_none() ? -1 : float_(v); }
  void set_zorder(double v) { z = v; }
  void set_linewidth(double v) { width = v; }
  void set_linestyle(const Any& v) { dash = dashes_of(read(v), drawn); cap = dash.empty() ? Cap::Square : Cap::Butt; }
  void set_marker(const Str& v) { marker = v.to_std(); }
  void set_markersize(double v) { size = v; }
  void set_fontsize(const Any& v) { style.size = font_size(read(v), style.size); }
  void set_rotation(double v) { style.rotation = v; }
  void set_text(const Str& v) { text = v.to_std(); }
  Str get_text() const { return text; }
  void set_color(const Any& v) {
    color = color_of(read(v)), style.color = color;
    for (Shape& s : shapes) { if (s.fill.a > 0) s.fill = color; if (s.edge.a > 0 || s.fill.a > 0) s.edge = color; }
    if (kind == Points) colors = {color}, values.clear();
  }
  void set_facecolor(const Any& v) { for (Shape& s : shapes) s.fill = color_of(read(v)); if (kind == Points) colors = {color_of(read(v))}, values.clear(); }
  void set_edgecolor(const Any& v) { for (Shape& s : shapes) s.edge = color_of(read(v)); if (kind == Points) edges = {color_of(read(v))}; }
  void set_hatch(const Any&) { fail("PyToCPP's matplotlib does not support hatches"); }
  template <class A, class B>
  void set_data(const A& a, const B& b) { x = read(a).nums, y = read(b).nums; if (x.size() != y.size()) fail("x and y must have same first dimension"); }
  template <class A>
  void set_xdata(const A& a) { x = read(a).nums; }
  template <class B>
  void set_ydata(const B& b) { y = read(b).nums; }
  void set_clim(double a, double b) { low = a, high = b; }
  List<double> get_xdata() const { return numbers(x); }
  List<double> get_ydata() const { return numbers(y); }
  static List<double> numbers(const std::vector<double>& v) { List<double> l = List<double>::make(); for (double d : v) l.append(d); return l; }
  Box bounds() const { Box b; for (const Shape& s : shapes) b.add(s.path.bounds()); return b; }
  double get_height() const { return bounds().h(); }
  double get_width() const { return bounds().w(); }
  double get_x() const { return bounds().x0; }
  double get_y() const { return bounds().y0; }
  void remove();
  double scaled(double v) const { return log_norm ? (std::log(v) - std::log(low)) / (std::log(high) - std::log(low)) : high > low ? (v - low) / (high - low) : 0; }
  void draw(Canvas& c, Axes& a, const Box* clip);
  void legend_key(Canvas& c, const Box& at);
};
using ArtistRef = Ref<Artist>;

// ---- Axis: limits and ticks -------------------------------------------------------------------------------------
struct Tick { double at; std::string text; bool minor = false; };
struct Axis {
  bool horizontal = true;
  double lo = 0, hi = 1;
  bool automatic = true, inverted = false, log = false, grid = false, minor_grid = false, minor = false, shown = true, far = false;   // far: right or top
  std::vector<std::string> names;                           // categories
  bool fixed = false, named = false, no_text = false, integers = false;
  std::vector<double> at;
  std::vector<std::string> texts;
  std::string label;
  TextStyle label_style, tick_style;
  double pad = 4, length = 3.5, tick_width = 0.8, tick_pad = 3.5;
  int direction = 1;                                        // 1 out, -1 in, 0 both
  Color tick_color;
  bool marks = true;
  Color grid_color = Color::hex(0xb0b0b0);
  double grid_width = 0.8, grid_alpha = -1, margin = 0.05;
  std::vector<double> grid_dash;
  bool plain = false, scientific = false;
  std::string offset;                                       // "1e6" at the end of the axis
  std::function<std::string(double, int)> format;

  double index_of(const std::string& s) {
    for (std::size_t i = 0; i < names.size(); ++i) if (names[i] == s) return double(i);
    names.push_back(s);
    return double(names.size() - 1);
  }
  std::vector<double> values(const Arg& a) {                // numbers, or names that become 0, 1, 2...
    if (a.text()) return {index_of(a.s)};
    if (a.number()) return {a.n};
    if (!a.list()) fail<TypeError>("PyToCPP's matplotlib can plot numbers and texts, not a value of type '" + (a.none() ? "NoneType" : type_name(a.obj).to_std()) + "'");
    if (a.items.empty()) return a.nums;
    std::vector<double> out;
    for (const Arg& i : a.items) {
      if (i.list()) fail("x and y can be no greater than 2D, or PyToCPP's matplotlib expects a flat list here");
      out.push_back(i.none() ? std::nan("") : i.text() ? index_of(i.s) : i.number() ? i.n : values(i)[0]);
    }
    return out;
  }
  double place(double v) const { return log ? (std::log10(v) - std::log10(lo)) / (std::log10(hi) - std::log10(lo)) : (v - lo) / (hi - lo); }   // 0 to 1

  static std::vector<double> nice(double a, double b, int bins, bool whole) {
    double steps[] = {0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10, 20};
    const double dv = std::fabs(b - a), mean = (a + b) / 2;
    const double shift = dv == 0 || std::fabs(mean) / dv < 100 ? 0 : std::copysign(std::pow(10.0, std::floor(std::log10(std::fabs(mean)))), mean);
    const double scale = std::pow(10.0, std::floor(std::log10(dv / bins))), from = a - shift, to = b - shift, raw = (to - from) / bins;
    const auto close = [&](double ms, double edge, double step) {
      const double tol = shift != 0 ? std::min(0.4999, std::max(1e-10, std::pow(10.0, std::log10(std::fabs(shift) / step) - 12))) : 1e-10;
      return std::fabs(ms - edge) < tol;
    };
    int i = 0;
    while (i < 9 && steps[i] * scale < raw) ++i;
    std::vector<double> out;
    for (; i >= 0; --i) {
      double step = steps[i] * scale;
      if (whole && (step < 1 || std::fabs(step - std::round(step)) > 1e-3)) { if (step < 1) step = 1; else continue; }
      const double best = std::floor(from / step) * step;
      const auto low = [&](double x) { const double d = std::floor(x / step), m = x - d * step; return close(m / step, 1, step) ? d + 1 : d; };
      const auto high = [&](double x) { const double d = std::floor(x / step), m = x - d * step; return close(m / step, 0, step) ? d : d + 1; };
      out.clear();
      int inside = 0;
      for (double k = low(from - best); k <= high(to - best); ++k) { const double t = k * step + best; out.push_back(t + shift), inside += t <= to && t >= from; }
      if (inside >= 2 || (whole && step == 1)) break;
    }
    return out;
  }
  // The labels of evenly spaced numbers, as ScalarFormatter writes them.
  std::vector<std::string> written(const std::vector<double>& ticks) {
    offset.clear();
    const double a = std::min(lo, hi), b = std::max(lo, hi);
    std::vector<double> in;
    for (double t : ticks) if (t >= a - (b - a) * 1e-10 && t <= b + (b - a) * 1e-10) in.push_back(t);
    double shift = 0;
    if (in.size() > 1 && !plain) {
      const double l = in.front(), h = in.back();
      if (l != h && !(l <= 0 && h >= 0)) {
        const double small = std::min(std::fabs(l), std::fabs(h)), big = std::max(std::fabs(l), std::fabs(h));
        int o = int(std::ceil(std::log10(big)));
        while (std::floor(small / std::pow(10.0, o)) == std::floor(big / std::pow(10.0, o))) --o;
        ++o;
        if ((big - small) / std::pow(10.0, o) <= 1e-2) { o = int(std::ceil(std::log10(big))); while (std::floor(big / std::pow(10.0, o)) - std::floor(small / std::pow(10.0, o)) <= 1) --o; ++o; }
        const double k = std::floor(big / std::pow(10.0, o));
        if (k >= 1000) shift = std::copysign(k * std::pow(10.0, o), l);
      }
    }
    double most = 0;
    for (double t : in) most = std::max(most, std::fabs(t - shift));
    int order = shift != 0 ? int(std::floor(std::log10(b - a))) : most == 0 ? 0 : int(std::floor(std::log10(most)));
    if (plain || (!scientific && order > -5 && order < 6)) order = 0;
    const double by = std::pow(10.0, order);
    std::vector<double> all;
    for (double t : in.size() < 2 ? [&] { auto v = ticks; v.push_back(a), v.push_back(b); return v; }() : in) all.push_back((t - shift) / by);
    const auto [mn, mx] = std::minmax_element(all.begin(), all.end());
    double range = *mx - *mn;
    if (range == 0) for (double v : all) range = std::max(range, std::fabs(v));
    if (range == 0) range = 1;
    const int oom = int(std::floor(std::log10(range)));
    int digits = std::max(0, 3 - oom);
    for (const double limit = 1e-3 * std::pow(10.0, oom); digits >= 0; --digits) {
      double worst = 0;
      const double k = std::pow(10.0, digits);
      for (double v : all) worst = std::max(worst, std::fabs(v - std::nearbyint(v * k) / k));
      if (worst >= limit) break;
    }
    digits = std::max(0, digits + 1);
    std::vector<std::string> out;
    for (double t : ticks) {
      char s[80];
      double v = (t - shift) / by;
      if (std::fabs(v) < 1e-8) v = 0;
      std::snprintf(s, sizeof s, "%.*f", digits, v);
      out.push_back(minus(s));
    }
    if (order) offset = minus("1e" + std::to_string(order));
    if (shift != 0) { const Str t = format_(shift); offset = offset + (shift > 0 ? "+" : "") + minus(t.to_std()); }
    return out;
  }
  static Str format_(double v) { char s[40]; std::snprintf(s, sizeof s, "%.10g", v); if (std::fabs(v) >= 1e4) { std::snprintf(s, sizeof s, "%.10e", v); std::string t = s; const auto e = t.find('e'); std::string m = t.substr(0, e); while (m.back() == '0') m.pop_back(); if (m.back() == '.') m.pop_back(); return m + "e" + std::to_string(std::atoi(t.c_str() + e + 1)); } return Str(s); }
  static std::string minus(std::string s) { for (std::size_t i; (i = s.find('-')) != std::string::npos;) s.replace(i, 1, "\u2212"); return s; }

  std::vector<Tick> ticks(double length_px, double dpi) {   // of the visible part
    std::vector<Tick> out;
    const double a = std::min(lo, hi), b = std::max(lo, hi), points = length_px / dpi * 72;
    offset.clear();
    std::vector<double> places;
    std::vector<std::string> words;
    if (fixed) places = at;
    else if (!names.empty()) for (std::size_t i = 0; i < names.size(); ++i) places.push_back(double(i)), words.push_back(names[i]);
    else if (log) {
      const int from = int(std::ceil(std::log10(a) - 1e-9)), to = int(std::floor(std::log10(b) + 1e-9)), most = std::clamp(int(points / (tick_style.size * (horizontal ? 3 : 2))), 2, 9);
      int stride = 1;
      while ((to - from) / stride + 1 > most) ++stride;
      for (int e = int(std::floor(std::log10(a))); e <= to; ++e) {
        if (e >= from && (e - from) % stride == 0) places.push_back(std::pow(10.0, e)), words.push_back("$10^{" + std::to_string(e) + "}$");
        if (stride == 1) for (int k = 2; k < 10; ++k) if (const double v = k * std::pow(10.0, e); v >= a && v <= b) out.push_back({v, "", true});
      }
      if (places.size() < 2) for (Tick& t : out) { const double e = std::floor(std::log10(t.at)); const int k = int(std::lround(t.at / std::pow(10.0, e))); if (places.empty() || k == 2 || k == 3 || k == 4 || k == 6) t.text = "$" + std::to_string(k) + " \\times 10^{" + std::to_string(int(e)) + "}$"; }
    } else places = nice(a, b, std::clamp(int(points / (tick_style.size * (horizontal ? 3 : 2))), 1, 9), integers);
    if (named) words = texts;
    else if (words.empty() && !no_text) words = written(places);
    if (format) { words.clear(); int i = 0; for (double v : places) words.push_back(v >= a - (b - a) * 1e-10 && v <= b + (b - a) * 1e-10 ? format(v, i) : ""), ++i; offset.clear(); }
    for (std::size_t i = 0; i < places.size(); ++i)
      if (places[i] >= a - (b - a) * 1e-10 && places[i] <= b + (b - a) * 1e-10) out.push_back({places[i], !no_text && i < words.size() ? words[i] : ""});
    if (minor && !log && places.size() > 1) {
      const double step = places[1] - places[0], lead = step / std::pow(10.0, std::floor(std::log10(step)));
      const int n = std::fabs(lead - 1) < 1e-6 || std::fabs(lead - 2.5) < 1e-6 || std::fabs(lead - 5) < 1e-6 || std::fabs(lead - 10) < 1e-6 ? 5 : 4;
      for (double v = places[0] - step; v <= b + step; v += step)
        for (int k = 1; k < n; ++k) if (const double t = v + step * k / n; t >= a && t <= b) out.push_back({t, "", true});
    }
    return out;
  }
};

class Transform final : public Object {
 public:
  char kind;                                                // 'd' data, 'b' axes, 'f' figure
  explicit Transform(char k) : kind(k) {}
  Str py_type_name() override { return "Transform"; }
};
class Spine final : public Object {
 public:
  bool visible = true;
  Color color;
  double width = 0.8;
  Str py_type_name() override { return "Spine"; }
  void set_visible(bool v) { visible = v; }
  void set_color(const Any& v) { color = color_of(read(v)); }
  void set_linewidth(double v) { width = v; }
};
class Spines final : public Object {
 public:
  std::array<Ref<Spine>, 4> all{make<Spine>(), make<Spine>(), make<Spine>(), make<Spine>()};   // left right bottom top
  Str py_type_name() override { return "Spines"; }
  Ref<Spine> get(const std::string& n) const {
    static constexpr const char* names[] = {"left", "right", "bottom", "top"};
    for (int i = 0; i < 4; ++i) if (n == names[i]) return all[i];
    throw_key_error(Any(Str(n)));
  }
  Ref<Spine> left() const { return all[0]; }
  Ref<Spine> right() const { return all[1]; }
  Ref<Spine> bottom() const { return all[2]; }
  Ref<Spine> top() const { return all[3]; }
};
struct Legend {
  bool on = false, frame = true;
  std::string loc = "best", title;
  double size = 10, alpha = 0.8, title_size = 10, anchor_x = -1, anchor_y = -1;
  bool anchored = false;
  int columns = 1;
  Color face{1, 1, 1, 1}, edge{0.8, 0.8, 0.8, 1};
  std::vector<std::pair<ArtistRef, std::string>> rows;
};
}  // namespace py::mpl
