// matplotlib, part 3: axes with their charts, figures and layout.
#pragma once

#include "mod_matplotlib_figure.hpp"

namespace py::mpl {
using Artists = py::List<ArtistRef>;

inline KwArg names_of(const Arg& a) {                       // the dict given as bbox= or arrowprops=
  KwArg out = KwArg::make();
  if (a.none()) return out;
  if (a.obj.is_none() || type_name(a.obj) != Str("dict")) fail<TypeError>("a dict is needed for bbox and arrowprops");
  for (Any key : a.obj) out.set(key.as_str(), a.obj.object()->py_getitem(key));
  return out;
}

class Axes final : public Object {
 public:
  Figure* figure;
  Axis x, y;
  std::vector<ArtistRef> artists;
  std::string titles[3];                                    // left, center, right
  TextStyle title_styles[3];
  double title_pad = 6;
  Legend legend_;
  Ref<Spines> spines_ = make<Spines>();
  bool frame = true, visible = true, equal = false, twin = false, patch = true;
  Color face{1, 1, 1, 1};
  std::size_t next_line = 0, next_patch = 0;
  std::vector<Axes*> same_x{this}, same_y{this};            // shared limits, this one among them
  // Where: a cell of a grid, or a given rectangle.
  int rows = 1, cols = 1, r0 = 0, r1 = 1, c0 = 0, c1 = 1;
  std::vector<double> row_ratios, col_ratios;
  bool placed = false;
  Box place;
  Axes* bar_of = nullptr;                                   // a colorbar of these axes
  ArtistRef bar_for;
  bool bar_flat = false;
  double bar_part = 0.15, bar_pad = 0.05, bar_shrink = 1, bar_aspect = 20;
  std::vector<Axes*> bars;
  int serial = 0;

  explicit Axes(Figure* f) : figure(f) {
    const Settings& s = settings();
    x.horizontal = true, y.horizontal = false;
    for (Axis* a : {&x, &y}) {
      a->label_style.size = s.label ? s.label : s.font, a->grid = s.grid, a->grid_alpha = s.grid_alpha == 1 ? -1 : s.grid_alpha;
      const double t = a == &x ? s.xtick : s.ytick;
      a->tick_style.size = t ? t : s.font;
    }
    for (TextStyle& t : title_styles) t.size = s.title ? s.title : s.font * 1.2, t.ha = "center";
    title_styles[0].ha = "left", title_styles[2].ha = "right";
    spines_->all[1]->visible = s.right, spines_->all[3]->visible = s.top;
  }
  Str py_type_name() override { return "Axes"; }
  Any py_call_method(std::string_view name, const py::Args& args) override;

  Axis& axis_of(char c) { return c == 'x' ? x : y; }
  Color next_color(bool line) { auto& n = line ? next_line : next_patch; return settings().cycle[n++ % settings().cycle.size()]; }
  ArtistRef add(Artist::Kind kind) { auto a = make<Artist>(); a->kind = kind, a->axes = this, artists.push_back(a); return a; }
  static Artists list(const std::vector<ArtistRef>& v) { Artists l = Artists::make(); for (const auto& a : v) l.append(a); return l; }
  static void same(const std::vector<double>& a, const std::vector<double>& b) {
    if (a.size() != b.size()) fail("x and y must have same first dimension, but have shapes (" + std::to_string(a.size()) + ",) and (" + std::to_string(b.size()) + ",)");
  }
  static void spread(std::vector<double>& v, std::size_t n, const std::string& what) {
    if (v.size() == 1) v.assign(n, v[0]);
    if (v.size() != n) fail("shape mismatch: objects cannot be broadcast to a single shape: " + what + " has " + std::to_string(v.size()) + " items, not " + std::to_string(n));
  }
  static std::string label_of(Call& c) {
    const Arg a = c.take("label");
    return a.none() ? "" : a.text() ? a.s : a.number() ? str(a.kind == Arg::Bool ? Any(a.n != 0) : a.n == std::floor(a.n) ? Any(Int(static_cast<std::int64_t>(a.n))) : Any(a.n)).to_std() : (fail<TypeError>("PyToCPP: a label must be a str"), "");
  }
  void line_style(Call& c, Artist& a) {
    a.width = c.num("linewidth", a.width);
    if (const Arg s = c.take("linestyle"); !s.none()) a.dash = dashes_of(s, a.drawn);
    if (!a.dash.empty() && a.cap == Cap::Square) a.cap = Cap::Butt;
    if (const Arg m = c.take("marker"); !m.none()) a.marker = m.s;
    if (const Arg k = c.take("color"); !k.none()) a.color = color_of(k);
    a.size = c.num("markersize", a.size), a.edge_width = c.num("markeredgewidth", a.edge_width);
    if (const Arg k = c.take("markerfacecolor"); !k.none()) a.face = color_of(k), a.face_auto = false;
    if (const Arg k = c.take("markeredgecolor"); !k.none()) a.edge = color_of(k), a.edge_auto = false;
    common(c, a);
  }
  static void common(Call& c, Artist& a) {
    a.alpha = c.num("alpha", a.alpha), a.z = c.num("zorder", a.z), a.visible = c.flag("visible", a.visible), a.clipped = c.flag("clip_on", a.clipped);
    if (c.has("label")) a.label = label_of(c);
    if (const Arg t = c.take("transform"); !t.none()) {
      const char k = !t.obj.is_none() ? cast<Ref<Transform>>(t.obj)->kind : 'd';
      if (k != 'd') a.across = k, a.clipped = k == 'b' && a.kind != Artist::Words;
    }
  }

  // ---- Charts ------------------------------------------------------------------------------------------------
  Artists plot_(Args_ args, const KwArg& kw, std::string name = "plot") {
    std::vector<ArtistRef> made;
    for (std::size_t i = 0; i < args.size();) {
      std::vector<double> xs, ys;
      const bool two = i + 1 < args.size() && !args[i + 1].text();
      std::vector<std::vector<double>> columns;
      const Arg& last = two ? args[i + 1] : args[i];
      if (last.list() && !last.items.empty() && last.items[0].list()) {      // a table: one line for each column
        for (std::size_t k = 0; k < last.items[0].size(); ++k) {
          columns.emplace_back();
          for (const Arg& row : last.items) columns.back().push_back(y.values(row).at(k));
        }
        if (two) xs = x.values(args[i]);
      } else if (two) xs = x.values(args[i]), ys = y.values(last);
      else ys = y.values(last);
      i += two ? 2 : 1;
      std::string format;
      if (i < args.size() && args[i].text()) format = args[i++].s;
      if (columns.empty()) columns.push_back(std::move(ys));
      for (auto& column : columns) {
        auto a = add(Artist::Line);
        a->x = xs;
        if (!two) for (std::size_t k = 0; k < column.size(); ++k) a->x.push_back(double(k));
        a->y = std::move(column);
        if (a->x.size() != a->y.size()) { artists.pop_back(); same(a->x, a->y); }
        a->width = settings().line, a->size = settings().marker;
        Call c(name, {}, kw);
        bool colored = c.has("color");
        if (!format.empty()) colored |= formatted(format, *a);
        line_style(c, *a), c.end();
        if (!colored) a->color = next_color(true);
        made.push_back(a);
      }
    }
    return list(made);
  }
  static bool formatted(const std::string& f, Artist& a) {  // "r--o"; true if it names a color
    bool colored = false, line = false, mark = false;
    if (Color c; f.size() > 1 && f.find_first_of("-:.") == std::string::npos && parse_color(Arg::of(f), c)) return a.color = c, true;
    const auto bad = [&](const std::string& why) { fail("'" + f + "' is not a valid format string (" + why + ")"); };
    for (std::size_t i = 0; i < f.size();) {
      const std::string two = f.substr(i, 2), one = f.substr(i, 1);
      if (two == "--" || two == "-." || one == "-" || one == ":") {
        if (line) bad("two linestyle symbols");
        const std::string s = two == "--" || two == "-." ? two : one;
        a.dash = dashes_of(Arg::of(s), a.drawn), line = true, i += s.size();
      } else if (std::string(".,ov^<>12348spP*hH+xXDd|_").find(one) != std::string::npos) {
        if (mark) bad("two marker symbols");
        a.marker = one, mark = true, ++i;
      } else if (std::string("bgrcmykw").find(one) != std::string::npos) {
        if (colored) bad("two color symbols");
        parse_color(Arg::of(one), a.color), colored = true, ++i;
      } else if (one == "C" && i + 1 < f.size() && std::isdigit(static_cast<unsigned char>(f[i + 1]))) {
        parse_color(Arg::of(f.substr(i, 2)), a.color), colored = true, i += 2;
      } else bad("unrecognized character '" + one + "'");
    }
    if (mark && !line) a.drawn = false;
    return colored;
  }
  std::vector<Color> colors_for(const Arg& a, std::size_t n) {   // one color, or a list of them
    std::vector<Color> out;
    if (a.none()) return out;
    if (Color c; parse_color(a, c)) return {c};
    if (!a.list()) return {color_of(a)};
    for (std::size_t i = 0; i < a.size(); ++i) out.push_back(color_of(a.at(i)));
    if (out.empty()) return out;
    for (std::size_t i = out.size(); i < n; ++i) out.push_back(out[i % a.size()]);
    return out;
  }
  static void norm(Call& c, Artist& a) {
    a.map = c.str("cmap", "viridis"), color_in(a.map, 0);
    double lo = 1e300, hi = -1e300;
    for (double v : a.values) if (std::isfinite(v)) lo = std::min(lo, v), hi = std::max(hi, v);
    if (lo > hi) lo = 0, hi = 1;
    a.low = c.num("vmin", lo), a.high = c.num("vmax", hi);
    if (const std::string n = c.str("norm", "linear"); n == "log") a.log_norm = true;
    else if (n != "linear") fail("PyToCPP's matplotlib has only the norms 'linear' and 'log'");
  }
  ArtistRef scatter_(Args_ args, const KwArg& kw) {
    Call c("scatter", args, kw, {"x", "y", "s", "c", "marker"});
    std::vector<double> xs = x.values(c.need("x")), ys = y.values(c.need("y"));
    if (xs.size() != ys.size()) fail("x and y must be the same size");
    auto a = make<Artist>();
    a->kind = Artist::Points, a->axes = this, a->z = 1, a->x = xs, a->y = ys;
    const Arg s = c.take("s");
    a->sizes = s.none() ? std::vector<double>{settings().marker * settings().marker} : s.number() ? std::vector<double>{s.n} : s.nums;
    if (a->sizes.empty() || (a->sizes.size() != 1 && a->sizes.size() != xs.size())) fail("s must be a scalar, or float array-like with the same size as x and y");
    a->marker = c.str("marker", "o");
    const Arg k = c.take("c"), color = c.take("color"), face = c.take("facecolor"), edge = c.take("edgecolor");
    if (k.list() && !k.nums.empty() && (k.nums.size() == xs.size() || (k.nums.size() != 3 && k.nums.size() != 4))) {
      if (k.nums.size() != xs.size()) fail("'c' argument has " + std::to_string(k.nums.size()) + " elements, which is inconsistent with 'x' and 'y' with size " + std::to_string(xs.size()) + ".");
      a->values = k.nums;
      norm(c, *a);
    } else {
      c.take("cmap"), c.take("vmin"), c.take("vmax");
      a->colors = colors_for(!k.none() ? k : !color.none() ? color : face, xs.size());
      if (a->colors.empty()) a->colors = {next_color(false)};
    }
    if (edge.none() ? !color.none() : edge.s != "face") a->edges = colors_for(edge.none() ? color : edge, xs.size());
    a->width = c.num("linewidth", edge.none() || edge.s == "face" ? 1.0 : 1.5);
    common(c, *a), c.end();
    return artists.push_back(a), a;
  }
  static Path pie_slice(Pt c, double r, double inner, double from, double to) {
    Path p;
    if (inner <= 0) p.move(c.x, c.y);
    p.add(Path::arc(c, r, r, from, to, inner <= 0));
    if (inner > 0) p.add(Path::arc(c, inner, inner, to, from, true));
    p.close();
    return p;
  }
  Artists bars_(Args_ args, const KwArg& kw, bool flat) {
    Call c(flat ? "barh" : "bar", args, kw, flat ? std::initializer_list<const char*>{"y", "width", "height", "left"} : std::initializer_list<const char*>{"x", "height", "width", "bottom"});
    Axis &along = flat ? y : x, &up = flat ? x : y;
    std::vector<double> at = along.values(c.need(flat ? "y" : "x")), tall = up.values(c.need(flat ? "width" : "height"));
    const auto numbers = [&](const char* k, double otherwise) { const Arg a = c.take(k); return a.none() ? std::vector<double>{otherwise} : a.number() ? std::vector<double>{a.n} : a.nums; };
    std::vector<double> wide = numbers(flat ? "height" : "width", 0.8), base = numbers(flat ? "left" : "bottom", up.log ? 1e-300 : 0);
    const std::size_t n = std::max({at.size() == 1 ? 1 : at.size(), tall.size(), std::size_t(at.empty() ? 0 : 1)});
    spread(at, n, "x"), spread(tall, n, "height"), spread(wide, n, "width"), spread(base, n, "bottom");
    const std::string align = c.str("align", "center");
    if (align != "center" && align != "edge") fail("'" + align + "' is not a valid value for align; supported values are 'center', 'edge'");
    const Arg color = c.take("color"), face = c.take("facecolor");
    std::vector<Color> fills = colors_for(color.none() ? face : color, n), edges = colors_for(c.take("edgecolor"), n);
    if (fills.empty()) fills = {next_color(false)};
    const Arg widths = c.take("linewidth");
    const double line = widths.none() ? 1.0 : widths.n;
    const Arg label = c.take("label");
    std::string whole;
    if (!label.list() && !label.none()) c.set("label", label), whole = label_of(c);
    if (label.list() && label.size() != n) fail("number of labels (" + std::to_string(label.size()) + ") does not match number of bars (" + std::to_string(n) + ").");
    const Arg xerr = c.take("xerr"), yerr = c.take("yerr"), cap = c.take("capsize"), ecolor = c.take("ecolor"), ticks = c.take("tick_label");
    const double alpha = c.num("alpha", -1), z = c.num("zorder", 1);
    c.end();
    std::vector<ArtistRef> made;
    for (std::size_t i = 0; i < n; ++i) {
      auto a = add(Artist::Shapes);
      const double p = align == "center" ? at[i] - wide[i] / 2 : at[i], q = base[i] + tall[i];
      Shape s{flat ? Path::rect(base[i], p, q, p + wide[i]) : Path::rect(p, base[i], p + wide[i], q), fills[i % fills.size()], {0, 0, 0, 0}};
      if (!edges.empty()) s.edge = edges[i % edges.size()];
      (flat ? a->sticky_x : a->sticky_y).push_back(base[i]);
      a->shapes = {s}, a->z = z, a->width = line, a->alpha = alpha, a->label = label.list() ? label.at(i).s : i == 0 ? whole : "", a->container = !label.list();
      made.push_back(a);
    }
    if (const Arg& e = flat ? xerr : yerr; !e.none())
      for (std::size_t i = 0; i < n; ++i) {
        const Arg& high = !e.items.empty() && e.items[0].list() ? e.items.back() : e;
        made[i]->error = high.number() ? high.n : high.nums.at(i < high.nums.size() ? i : 0);
      }
    if (!xerr.none() || !yerr.none()) {
      KwArg k = KwArg::make();
      std::vector<double> ends;
      for (std::size_t i = 0; i < n; ++i) ends.push_back(base[i] + tall[i]);
      std::vector<double> mid = at;
      if (align == "edge") for (std::size_t i = 0; i < n; ++i) mid[i] += wide[i] / 2;
      errors(flat ? ends : mid, flat ? mid : ends, xerr, yerr, ecolor.none() ? Color{} : color_of(ecolor), settings().line, cap.none() ? 0 : cap.n, 2, alpha);
    }
    if (!ticks.none()) { along.fixed = along.named = true, along.at = at, along.texts.clear(); for (std::size_t i = 0; i < ticks.size(); ++i) along.texts.push_back(ticks.at(i).s); }
    return list(made);
  }
  void errors(const std::vector<double>& xs, const std::vector<double>& ys, const Arg& xerr, const Arg& yerr, Color color, double width, double cap, double z, double alpha) {
    for (int k = 0; k < 2; ++k) {
      const Arg& e = k ? yerr : xerr;
      if (e.none()) continue;
      std::vector<double> low, high;
      if (e.number()) low = high = {e.n};
      else if (e.items.size() == 2 && e.items[0].list()) low = e.items[0].nums, high = e.items[1].nums;
      else low = high = e.nums;
      spread(low, xs.size(), "xerr or yerr"), spread(high, xs.size(), "xerr or yerr");
      auto a = add(Artist::Shapes);
      a->width = width, a->z = z, a->alpha = alpha;
      std::vector<double> cx, cy;
      for (std::size_t i = 0; i < xs.size(); ++i) {
        if (low[i] < 0 || high[i] < 0) fail(std::string("'") + (k ? "y" : "x") + "err' must not contain negative values");
        Path p;
        const Pt from = k ? Pt{xs[i], ys[i] - low[i]} : Pt{xs[i] - low[i], ys[i]}, to = k ? Pt{xs[i], ys[i] + high[i]} : Pt{xs[i] + high[i], ys[i]};
        p.move(from.x, from.y), p.line(to.x, to.y);
        a->shapes.push_back({p, {0, 0, 0, 0}, color}), cx.insert(cx.end(), {from.x, to.x}), cy.insert(cy.end(), {from.y, to.y});
      }
      if (cap > 0) {
        auto m = add(Artist::Line);
        m->x = cx, m->y = cy, m->drawn = false, m->marker = k ? "_" : "|", m->size = 2 * cap, m->color = color, m->z = z, m->alpha = alpha;
      }
    }
  }
  ArtistRef errorbar_(Args_ args, const KwArg& kw) {
    Call c("errorbar", args, kw, {"x", "y", "yerr", "xerr", "fmt"});
    const std::vector<double> xs = x.values(c.need("x")), ys = y.values(c.need("y"));
    if (xs.size() != ys.size()) fail("'x' and 'y' must have the same size");
    auto a = make<Artist>();
    a->container = true, a->axes = this, a->x = xs, a->y = ys, a->width = settings().line, a->size = settings().marker;
    const std::string format = c.str("fmt", "");
    bool colored = c.has("color");
    if (format == "none") a->drawn = false; else if (!format.empty()) colored |= formatted(format, *a);
    const Arg xerr = c.take("xerr"), yerr = c.take("yerr"), ecolor = c.take("ecolor");
    const double cap = c.num("capsize", 0), width = c.num("elinewidth", -1);
    c.only("capthick", {});
    line_style(c, *a), c.end();
    if (!colored) a->color = next_color(true);
    errors(xs, ys, xerr, yerr, ecolor.none() ? a->color : color_of(ecolor), width >= 0 ? width : a->width, cap, a->z, a->alpha);
    return artists.push_back(a), a;
  }
  Tuple<List<double>, List<double>, Artists> hist_(Args_ args, const KwArg& kw) {
    Call c("hist", args, kw, {"x", "bins", "range", "density", "weights", "cumulative", "bottom", "histtype", "align", "orientation"});
    const Arg data = c.need("x"), bins = c.take("bins"), range = c.take("range"), weights = c.take("weights"), label = c.take("label"), color = c.take("color");
    std::vector<std::vector<double>> sets;
    if (data.list() && !data.items.empty() && data.items[0].list()) for (const Arg& a : data.items) sets.push_back(x.values(a)); else sets.push_back(x.values(data));
    const bool density = c.flag("density", false), cumulative = c.flag("cumulative", false), stacked = c.flag("stacked", false), log = c.flag("log", false);
    const std::string type = c.str("histtype", "bar"), orientation = c.str("orientation", "vertical");
    if (type != "bar" && type != "step" && type != "stepfilled" && type != "barstacked") fail("'" + type + "' is not a valid value for histtype; supported values are 'bar', 'barstacked', 'step', 'stepfilled'");
    if (orientation != "vertical" && orientation != "horizontal") fail("'" + orientation + "' is not a valid value for orientation; supported values are 'vertical', 'horizontal'");
    if (c.str("align", "mid") != "mid") fail("PyToCPP's matplotlib supports only align='mid' in hist()");
    if (stacked && density) fail("PyToCPP's matplotlib does not support stacked together with density in hist()");
    const bool flat = orientation == "horizontal", stack = stacked || type == "barstacked";
    double lo = 1e300, hi = -1e300;
    for (const auto& s : sets) for (double v : s) if (std::isfinite(v)) lo = std::min(lo, v), hi = std::max(hi, v);
    if (lo > hi) lo = 0, hi = 1;
    if (!range.none()) lo = range.nums.at(0), hi = range.nums.at(1);
    std::vector<double> edges;
    if (bins.list()) {
      edges = bins.nums;
      if (!std::is_sorted(edges.begin(), edges.end())) fail("`bins` must increase monotonically, when an array");
      if (edges.size() < 2) fail("PyToCPP: hist() needs at least two edges");
    } else {
      int n = bins.none() ? 10 : int(bins.n);
      if (lo == hi) lo -= 0.5, hi += 0.5;
      if (bins.text()) {
        if (bins.s != "auto" && bins.s != "sturges" && bins.s != "fd" && bins.s != "sqrt") fail("PyToCPP's matplotlib does not support bins='" + bins.s + "'");
        std::vector<double> s;
        for (const auto& d : sets) s.insert(s.end(), d.begin(), d.end());
        std::sort(s.begin(), s.end());
        const double k = double(s.size()), sturges = (hi - lo) / (std::log2(k) + 1);
        const auto at = [&](double q) { const double p = q * (k - 1); const std::size_t i = std::size_t(p); return s[i] + (i + 1 < s.size() ? (s[i + 1] - s[i]) * (p - double(i)) : 0); };
        const double fd = 2 * (at(0.75) - at(0.25)) / std::cbrt(k);
        const double w = bins.s == "sqrt" ? (hi - lo) / std::sqrt(k) : bins.s == "sturges" ? sturges : bins.s == "fd" ? fd : fd > 0 ? std::min(fd, sturges) : sturges;
        n = w > 0 ? int(std::ceil((hi - lo) / w)) : 1;
      }
      if (n < 1) fail("`bins` must be positive, when an integer");
      for (int i = 0; i <= n; ++i) edges.push_back(i == n ? hi : lo + i * ((hi - lo) / n));
    }
    const std::size_t n = edges.size() - 1;
    std::vector<std::vector<double>> counts;
    for (std::size_t k = 0; k < sets.size(); ++k) {
      std::vector<double> h(n);
      std::vector<double> w = weights.none() ? std::vector<double>{} : weights.items.empty() ? weights.nums : weights.items.at(k).nums;
      if (!w.empty() && w.size() != sets[k].size()) fail("weights should have the same shape as x");
      double total = 0;
      for (std::size_t i = 0; i < sets[k].size(); ++i) {
        const double v = sets[k][i];
        if (!(v >= edges.front() && v <= edges.back())) continue;
        const std::size_t b = std::min<std::size_t>(std::size_t(std::upper_bound(edges.begin(), edges.end(), v) - edges.begin()) - 1, n - 1);
        h[b] += w.empty() ? 1 : w[i], total += w.empty() ? 1 : w[i];
      }
      if (density) for (std::size_t i = 0; i < n; ++i) h[i] /= total * (edges[i + 1] - edges[i]);
      if (cumulative) for (std::size_t i = 0; i < n; ++i) { if (density) h[i] *= edges[i + 1] - edges[i]; if (i) h[i] += h[i - 1]; }
      counts.push_back(h);
    }
    if (log) (flat ? x : y).log = true;
    const std::vector<Color> colors = colors_for(color, sets.size()), edge = colors_for(c.take("edgecolor"), 1), face = colors_for(c.take("facecolor"), 1);
    const Arg bottom = c.take("bottom"), relative = c.take("rwidth");
    const double line = c.num("linewidth", type == "step" ? 1.0 : 1.0), alpha = c.num("alpha", -1), z = c.num("zorder", type == "step" ? 2 : 1);
    if (!bottom.none() && !bottom.number()) fail("PyToCPP's matplotlib supports only one number as bottom in hist()");
    std::vector<double> dash;
    bool shown = true;
    if (const Arg s = c.take("linestyle"); !s.none()) dash = dashes_of(s, shown);
    c.end();
    std::vector<ArtistRef> made;
    std::vector<double> under(n, bottom.none() ? 0 : bottom.n);
    const auto turned = [&](Path p) { return flat ? p.map([](Pt q) { return Pt{q.y, q.x}; }) : p; };
    for (std::size_t k = 0; k < sets.size(); ++k) {
      const Color own = colors.empty() ? next_color(type != "step") : colors[k % colors.size()];
      const Color fill = face.empty() ? own : face[0];
      const std::string text = label.none() ? "" : label.list() ? label.at(k).s : k == 0 ? label.s : "";
      if (type == "step" || type == "stepfilled") {
        Path p;
        p.move(edges[0], under[0]);
        for (std::size_t i = 0; i < n; ++i) p.line(edges[i], under[i] + counts[k][i]), p.line(edges[i + 1], under[i] + counts[k][i]);
        p.line(edges[n], under[n - 1]);
        auto a = add(Artist::Shapes);
        a->shapes = {{turned(p), type == "step" ? Color{0, 0, 0, 0} : fill, type == "step" ? (edge.empty() ? own : edge[0]) : edge.empty() ? Color{0, 0, 0, 0} : edge[0]}};
        a->label = text, a->width = line, a->alpha = alpha, a->z = z, a->dash = dash, (flat ? a->sticky_x : a->sticky_y).push_back(under[0]);
        made.push_back(a);
      } else for (std::size_t i = 0; i < n; ++i) {
        const bool side = sets.size() > 1 && !stack;
        const double w = edges[i + 1] - edges[i], share = relative.none() ? (side ? 0.8 : 1) : relative.n, one = w * share / (side ? double(sets.size()) : 1);
        const double from = edges[i] + w * (1 - share) / 2 + (side ? one * double(k) : 0);
        auto a = add(Artist::Shapes);
        a->shapes = {{turned(Path::rect(from, under[i], from + one, under[i] + counts[k][i])), fill, edge.empty() ? Color{0, 0, 0, 0} : edge[0]}};
        a->label = i == 0 ? text : "", a->width = line, a->alpha = alpha, a->z = z, (flat ? a->sticky_x : a->sticky_y).push_back(under[i]);
        made.push_back(a);
      }
      if (stack) for (std::size_t i = 0; i < n; ++i) under[i] += counts[k][i];
    }
    if (sets.size() > 1) fail("PyToCPP's matplotlib: call hist() once for each data set instead of with a list of them");
    return {Artist::numbers(counts[0]), Artist::numbers(edges), list(made)};
  }
  ArtistRef area(Call& c, const std::vector<std::pair<Path, bool>>& parts, bool line_cycle = false) {
    auto a = make<Artist>();
    a->kind = Artist::Shapes, a->axes = this, a->z = 1;
    const Arg color = c.take("color"), face = c.take("facecolor"), edge = c.take("edgecolor");
    const Color fill = !color.none() ? color_of(color) : !face.none() ? color_of(face) : next_color(line_cycle);
    const Color line = !edge.none() ? color_of(edge) : !color.none() ? color_of(color) : Color{0, 0, 0, 0};
    a->width = c.num("linewidth", 1);
    if (const Arg s = c.take("linestyle"); !s.none()) { bool on; a->dash = dashes_of(s, on); }
    common(c, *a), c.end();
    for (const auto& [p, closed] : parts) a->shapes.push_back({p, c.name == "fill" || closed ? fill : fill, line});
    return artists.push_back(a), a;
  }
  ArtistRef fill_between_(Args_ args, const KwArg& kw, bool flat) {
    Call c(flat ? "fill_betweenx" : "fill_between", args, kw, flat ? std::initializer_list<const char*>{"y", "x1", "x2", "where"} : std::initializer_list<const char*>{"x", "y1", "y2", "where"});
    Axis &along = flat ? y : x, &up = flat ? x : y;
    const std::vector<double> at = along.values(c.need(flat ? "y" : "x"));
    std::vector<double> one = up.values(c.need(flat ? "x1" : "y1"));
    const Arg second = c.take(flat ? "x2" : "y2"), where = c.take("where");
    std::vector<double> two = second.none() ? std::vector<double>{0} : up.values(second);
    spread(one, at.size(), "y1"), spread(two, at.size(), "y2");
    if (const std::string s = c.str("step", ""); !s.empty()) fail("PyToCPP's matplotlib does not support step in fill_between()");
    if (c.flag("interpolate", false)) fail("PyToCPP's matplotlib does not support interpolate in fill_between()");
    if (!where.none() && where.size() != at.size()) fail("where size (" + std::to_string(where.size()) + ") does not match 'x' size (" + std::to_string(at.size()) + ")");
    std::vector<std::pair<Path, bool>> parts;
    for (std::size_t i = 0; i < at.size();) {
      const auto on = [&](std::size_t k) { return (where.none() || where.at(k).n != 0) && std::isfinite(one[k]) && std::isfinite(two[k]); };
      if (!on(i)) { ++i; continue; }
      std::size_t j = i;
      while (j < at.size() && on(j)) ++j;
      Path p;
      const auto put = [&](std::size_t k, double v) { flat ? p.line(v, at[k]) : p.line(at[k], v); };
      if (j - i > 1) {
        for (std::size_t k = i; k < j; ++k) put(k, one[k]);
        for (std::size_t k = j; k-- > i;) put(k, two[k]);
        p.close(), parts.push_back({p, true});
      }
      i = j;
    }
    return area(c, parts);
  }
  Artists fill_(Args_ args, const KwArg& kw) {
    Call c("fill", {}, kw);
    if (args.size() < 2) fail<TypeError>("fill() needs x and y");
    if (args.size() > 2 && args[2].text()) c.set("color", args[2]);
    const std::vector<double> xs = x.values(args[0]), ys = y.values(args[1]);
    same(xs, ys);
    Path p;
    for (std::size_t i = 0; i < xs.size(); ++i) p.line(xs[i], ys[i]);
    p.close();
    return list({area(c, {{p, true}})});
  }
  Artists stackplot_(Args_ args, const KwArg& kw) {
    if (args.size() < 2) fail<TypeError>("stackplot() needs x and at least one y");
    Call c("stackplot", {}, kw);
    const std::vector<double> xs = x.values(args[0]);
    std::vector<std::vector<double>> sets;
    for (std::size_t i = 1; i < args.size(); ++i)
      if (args[i].list() && !args[i].items.empty() && args[i].items[0].list()) for (const Arg& a : args[i].items) sets.push_back(y.values(a)); else sets.push_back(y.values(args[i]));
    const Arg labels = c.take("labels"), colors = c.take("colors");
    const std::vector<Color> own = colors_for(colors, sets.size());
    const double alpha = c.num("alpha", -1);
    c.end();
    std::vector<double> under(xs.size());
    std::vector<ArtistRef> made;
    for (std::size_t k = 0; k < sets.size(); ++k) {
      same(xs, sets[k]);
      std::vector<double> top = under;
      for (std::size_t i = 0; i < top.size(); ++i) top[i] += sets[k][i];
      Path p;
      for (std::size_t i = 0; i < xs.size(); ++i) p.line(xs[i], under[i]);
      for (std::size_t i = xs.size(); i-- > 0;) p.line(xs[i], top[i]);
      p.close();
      auto a = add(Artist::Shapes);
      a->shapes = {{p, own.empty() ? next_color(true) : own[k], {0, 0, 0, 0}}}, a->z = 1, a->alpha = alpha, a->label = k < labels.size() ? labels.at(k).s : "";
      a->sticky_y = {0}, under = top, made.push_back(a);
    }
    return list(made);
  }
  ArtistRef span(Args_ args, const KwArg& kw, bool upright, bool wide) {   // axhline axvline axhspan axvspan
    const std::string name = std::string(upright ? "axv" : "axh") + (wide ? "span" : "line");
    const char *a1 = upright ? "x" : "y", *lo = upright ? "ymin" : "xmin", *hi = upright ? "ymax" : "xmax", *m1 = upright ? "xmin" : "ymin", *m2 = upright ? "xmax" : "ymax";
    Call c(name, args, kw, wide ? std::initializer_list<const char*>{m1, m2, lo, hi} : std::initializer_list<const char*>{a1, lo, hi});
    Axis& ax = upright ? x : y;
    if (wide) {
      const double p = ax.values(c.need(m1))[0], q = ax.values(c.need(m2))[0], from = c.num(lo, 0), to = c.num(hi, 1);
      auto a = area(c, {{upright ? Path::rect(p, from, q, to) : Path::rect(from, p, to, q), true}});
      if (a->shapes[0].edge.a == 0) a->shapes[0].edge = a->shapes[0].fill;
      return a->across = upright ? 'y' : 'x', a;
    }
    const Arg at = c.take(a1);
    const double v = at.none() ? 0 : ax.values(at)[0], from = c.num(lo, 0), to = c.num(hi, 1);
    auto a = add(Artist::Line);
    a->width = settings().line, a->across = upright ? 'y' : 'x';
    a->x = upright ? std::vector<double>{v, v} : std::vector<double>{from, to}, a->y = upright ? std::vector<double>{from, to} : std::vector<double>{v, v};
    const bool colored = c.has("color");
    line_style(c, *a), c.end();
    if (!colored) a->color = Color::hex(0x1f77b4), a->color = settings().cycle[0];
    return a;
  }
  ArtistRef lines_(Args_ args, const KwArg& kw, bool upright) {   // hlines, vlines
    Call c(upright ? "vlines" : "hlines", args, kw, upright ? std::initializer_list<const char*>{"x", "ymin", "ymax", "color", "linestyle", "label"} : std::initializer_list<const char*>{"y", "xmin", "xmax", "color", "linestyle", "label"});
    Axis &one = upright ? x : y, &two = upright ? y : x;
    std::vector<double> at = one.values(c.need(upright ? "x" : "y")), lo = two.values(c.need(upright ? "ymin" : "xmin")), hi = two.values(c.need(upright ? "ymax" : "xmax"));
    const std::size_t n = std::max({at.size(), lo.size(), hi.size()});
    spread(at, n, "x"), spread(lo, n, "min"), spread(hi, n, "max");
    std::vector<Color> colors = colors_for(c.take("color"), n);
    if (colors.empty()) colors = {settings().cycle[0]};
    auto a = add(Artist::Shapes);
    a->width = c.num("linewidth", settings().line);
    if (const Arg s = c.take("linestyle"); !s.none()) { bool on; a->dash = dashes_of(s, on); }
    common(c, *a), c.end();
    for (std::size_t i = 0; i < n; ++i) {
      Path p;
      if (upright) p.move(at[i], lo[i]), p.line(at[i], hi[i]); else p.move(lo[i], at[i]), p.line(hi[i], at[i]);
      a->shapes.push_back({p, {0, 0, 0, 0}, colors[i % colors.size()]});
    }
    return a;
  }
  Artists step_(Args_ args, const KwArg& given) {
    KwArg kw = given.copy();
    std::string where = "pre";
    if (kw.contains(Str("where"))) where = read(kw.pop(Str("where"))).s;
    if (where != "pre" && where != "post" && where != "mid") fail("'" + where + "' is not a valid value for where; supported values are 'pre', 'post', 'mid'");
    Artists out = plot_(args, kw, "step");
    for (const auto& a : out) {
      std::vector<double> xs, ys;
      for (std::size_t i = 0; i < a->x.size(); ++i) {
        if (i) {
          const double m = (a->x[i - 1] + a->x[i]) / 2, p = where == "pre" ? a->x[i - 1] : where == "post" ? a->x[i] : m;
          xs.insert(xs.end(), {p, p}), ys.insert(ys.end(), {a->y[i - 1], a->y[i]});
        }
        xs.push_back(a->x[i]), ys.push_back(a->y[i]);
      }
      a->x = xs, a->y = ys;
    }
    return out;
  }
  ArtistRef stem_(Args_ args, const KwArg& kw) {
    Call c("stem", args, kw, {"x", "y"});
    Arg first = c.need("x"), second = c.take("y");
    std::vector<double> xs, ys;
    if (second.none()) { ys = y.values(first); for (std::size_t i = 0; i < ys.size(); ++i) xs.push_back(double(i)); }
    else xs = x.values(first), ys = y.values(second), same(xs, ys);
    const double bottom = c.num("bottom", 0);
    const std::string label = label_of(c);
    c.end();
    auto s = add(Artist::Shapes), m = add(Artist::Line), b = add(Artist::Line);
    for (std::size_t i = 0; i < xs.size(); ++i) { Path p; p.move(xs[i], bottom), p.line(xs[i], ys[i]), s->shapes.push_back({p, {0, 0, 0, 0}, settings().cycle[0]}); }
    m->x = xs, m->y = ys, m->marker = "o", m->drawn = false, m->color = settings().cycle[0], m->label = label, m->container = true;
    if (!xs.empty()) b->x = {*std::min_element(xs.begin(), xs.end()), *std::max_element(xs.begin(), xs.end())}, b->y = {bottom, bottom};
    b->color = settings().cycle[3 % settings().cycle.size()];
    return m;
  }
  Dict<Str, Artists> boxplot_(Args_ args, const KwArg& kw) {
    Call c("boxplot", args, kw, {"x"});
    const Arg data = c.need("x");
    std::vector<std::vector<double>> sets;
    if (data.items.empty() || !data.items[0].list()) sets.push_back(data.nums);
    else for (const Arg& a : data.items) sets.push_back(a.nums);
    const Arg positions = c.take("positions"), widths = c.take("widths"), old = c.take("labels"), names = c.take("tick_labels");
    const Arg& labels = names.none() ? old : names;
    const bool means = c.flag("showmeans", false), fliers = c.flag("showfliers", true), filled = c.flag("patch_artist", false);
    const bool upright = c.flag("vert", true) && c.str("orientation", "vertical") == "vertical";
    const double whis = c.num("whis", 1.5);
    c.end();
    std::vector<ArtistRef> boxes, medians, whiskers, caps, points, mean;
    std::vector<double> at;
    const auto line = [&](std::vector<ArtistRef>& to, std::vector<Pt> pts, Color color) {
      auto a = add(Artist::Line);
      for (Pt p : pts) a->x.push_back(upright ? p.x : p.y), a->y.push_back(upright ? p.y : p.x);
      a->color = color, a->width = 1, to.push_back(a);
      return a;
    };
    for (std::size_t k = 0; k < sets.size(); ++k) {
      std::vector<double> v = sets[k];
      const double p = positions.none() ? double(k + 1) : positions.nums.at(k);
      at.push_back(p);
      if (v.empty()) continue;
      std::sort(v.begin(), v.end());
      const auto q = [&](double f) { const double i = f * double(v.size() - 1); const std::size_t j = std::size_t(i); return v[j] + (j + 1 < v.size() ? (v[j + 1] - v[j]) * (i - double(j)) : 0); };
      const double q1 = q(0.25), q2 = q(0.5), q3 = q(0.75), reach = whis * (q3 - q1);
      const double span = sets.size() > 1 && positions.none() ? double(sets.size() - 1) : 0, w = (widths.none() ? std::clamp(0.15 * span, 0.15, 0.5) : widths.number() ? widths.n : widths.nums.at(k)) / 2;
      double lo = q1, hi = q3;
      for (double d : v) if (d >= q1 - reach) { lo = std::min(d, q1); break; }
      for (std::size_t i = v.size(); i-- > 0;) if (v[i] <= q3 + reach) { hi = std::max(v[i], q3); break; }
      if (filled) {
        auto a = add(Artist::Shapes);
        a->shapes = {{upright ? Path::rect(p - w, q1, p + w, q3) : Path::rect(q1, p - w, q3, p + w), settings().cycle[0], Color{}}}, a->width = 1, a->z = 2, boxes.push_back(a);
      } else line(boxes, {{p - w, q1}, {p + w, q1}, {p + w, q3}, {p - w, q3}, {p - w, q1}}, {});
      line(whiskers, {{p, q1}, {p, lo}}, {}), line(whiskers, {{p, q3}, {p, hi}}, {});
      line(caps, {{p - w / 2, lo}, {p + w / 2, lo}}, {}), line(caps, {{p - w / 2, hi}, {p + w / 2, hi}}, {});
      auto m = line(medians, {{p - w, q2}, {p + w, q2}}, settings().cycle[1 % settings().cycle.size()]);
      m->z = 2.1, m->cap = Cap::Butt;
      if (means) { double sum = 0; for (double d : v) sum += d; auto a = line(mean, {{p, sum / double(v.size())}}, settings().cycle[2]); a->drawn = false, a->marker = "^", a->z = 2.1; }
      if (fliers) {
        std::vector<Pt> out;
        for (double d : v) if (d < lo || d > hi) out.push_back({p, d});
        auto a = line(points, out, {});
        a->drawn = false, a->marker = "o", a->face = {0, 0, 0, 0}, a->face_auto = false;
      }
    }
    Axis& along = upright ? x : y;
    along.fixed = along.named = true, along.at = at, along.texts.clear();
    for (std::size_t k = 0; k < sets.size(); ++k) along.texts.push_back(!labels.none() ? labels.at(k).s : str(Any(at[k] == std::floor(at[k]) ? Any(Int(std::int64_t(at[k]))) : Any(at[k]))).to_std());
    if (along.automatic) { along.lo = *std::min_element(at.begin(), at.end()) - 0.5, along.hi = *std::max_element(at.begin(), at.end()) + 0.5, along.automatic = false; }
    Dict<Str, Artists> out = Dict<Str, Artists>::make();
    out.set("whiskers", list(whiskers)), out.set("caps", list(caps)), out.set("boxes", list(boxes)), out.set("medians", list(medians)), out.set("fliers", list(points)), out.set("means", list(mean));
    return out;
  }
  std::pair<std::vector<ArtistRef>, std::pair<std::vector<ArtistRef>, std::vector<ArtistRef>>> pie_all(Args_ args, const KwArg& kw) {
    Call c("pie", args, kw, {"x", "explode", "labels", "colors", "autopct", "pctdistance"});
    const std::vector<double> v = c.need("x").nums;
    double total = 0;
    for (double d : v) { if (!(d >= 0)) fail("Wedge sizes 'x' must be non negative values"); total += d; }
    if (!c.flag("normalize", true)) { if (total > 1) fail("Cannot plot an unnormalized pie with sum(x) > 1"); total = 1; }
    if (total == 0) fail("PyToCPP: the sum of a pie must not be 0");
    const Arg explode = c.take("explode"), labels = c.take("labels"), format = c.take("autopct"), wedge = c.take("wedgeprops"), words = c.take("textprops");
    const std::vector<Color> colors = colors_for(c.take("colors"), v.size());
    if (!labels.none() && labels.size() != v.size()) fail("'label' must be of length 'x'");
    if (!explode.none() && explode.size() != v.size()) fail("'explode' must be of length 'x'");
    const double inside = c.num("pctdistance", 0.6), outside = c.num("labeldistance", 1.1), radius = c.num("radius", 1), start = c.num("startangle", 0);
    const bool counter = c.flag("counterclock", true);
    if (c.flag("shadow", false)) fail("PyToCPP's matplotlib does not support shadow in pie()");
    c.end();
    Call w("wedgeprops", {}, names_of(wedge));
    const double ring = w.num("width", 0), line = w.num("linewidth", 1), alpha = w.num("alpha", -1);
    const Arg edge = w.take("edgecolor");
    w.end();
    std::vector<ArtistRef> wedges, texts, inner;
    double angle = start / 360;
    for (std::size_t i = 0; i < v.size(); ++i) {
      const double part = v[i] / total, next = angle + (counter ? part : -part), mid = M_PI * (angle + next);
      const double push = explode.none() ? 0 : explode.nums.at(i), cx = push * std::cos(mid), cy = push * std::sin(mid);
      auto a = add(Artist::Shapes);
      a->shapes = {{pie_slice({cx, cy}, radius, ring > 0 ? radius - ring : 0, 2 * M_PI * std::min(angle, next), 2 * M_PI * std::max(angle, next)), colors.empty() ? next_color(false) : colors[i], edge.none() ? Color{0, 0, 0, 0} : color_of(edge)}};
      a->z = 1, a->width = line, a->alpha = alpha, a->clipped = false, a->label = labels.none() ? "" : labels.at(i).s, wedges.push_back(a);
      const auto text = [&](double far, const std::string& s, bool center, std::vector<ArtistRef>& to) {
        auto t = add(Artist::Words);
        t->x = {cx + far * radius * std::cos(mid)}, t->y = {cy + far * radius * std::sin(mid)}, t->text = s, t->z = 3, t->clipped = false, t->style.size = settings().font;
        t->style.ha = center ? "center" : t->x[0] > 0 ? "left" : "right", t->style.va = "center";
        Call p("textprops", {}, names_of(words));
        text_style(p, t->style), p.end(), to.push_back(t);
      };
      if (outside > 0 || !labels.none()) text(outside, labels.none() ? "" : labels.at(i).s, false, texts);
      if (!format.none()) {
        std::string s;
        if (format.text()) s = str(mod(Str(format.s), Any(100 * part))).to_std();
        else { py::Args one; one.pos.push_back(Any(100 * part)); s = str(format.obj.object()->py_call(one)).to_std(); }
        text(inside, s, true, inner);
      }
      angle = next;
    }
    equal = true, frame = false, x.shown = y.shown = false;
    for (Axis* a : {&x, &y}) a->automatic = false, a->lo = -1.25, a->hi = 1.25;
    return {wedges, {texts, inner}};
  }
  Tuple<Artists, Artists> pie_(Args_ args, const KwArg& kw) { auto [w, t] = pie_all(args, kw); return {list(w), list(t.first)}; }
  Tuple<Artists, Artists, Artists> pie_auto_(Args_ args, const KwArg& kw) { auto [w, t] = pie_all(args, kw); return {list(w), list(t.first), list(t.second)}; }
  ArtistRef imshow_(Args_ args, const KwArg& kw) {
    Call c("imshow", args, kw, {"X", "cmap"});
    auto a = make<Artist>();
    grid_data(c.need("X"), *a, true);
    a->kind = Artist::Picture_, a->axes = this, a->z = 0;
    if (a->rgb) c.take("cmap"), c.take("vmin"), c.take("vmax"); else norm(c, *a);
    const std::string origin = c.str("origin", "upper"), aspect = c.has("aspect") && c.str("aspect", "") == "auto" ? "auto" : "equal";
    c.only("interpolation", {"nearest", "none", "antialiased", "auto"});
    a->origin_top = origin == "upper";
    const Arg extent = c.take("extent");
    const double w = a->columns, h = a->rows;
    const double e[4] = {-0.5, w - 0.5, a->origin_top ? h - 0.5 : -0.5, a->origin_top ? -0.5 : h - 0.5};
    if (!extent.none() && extent.nums.size() != 4) fail("extent must be (left, right, bottom, top)");
    for (int i = 0; i < 4; ++i) a->extent[i] = extent.none() ? e[i] : extent.nums[std::size_t(i)];
    common(c, *a), c.end();
    a->sticky_x = {a->extent[0], a->extent[1]}, a->sticky_y = {a->extent[2], a->extent[3]};
    if (aspect == "equal") equal = true;
    if (x.automatic) x.inverted = a->extent[0] > a->extent[1];
    if (y.automatic) y.inverted = a->extent[2] > a->extent[3];
    return artists.push_back(a), a;
  }
  static void grid_data(const Arg& d, Artist& a, bool colors) {
    if (!d.list() || d.items.empty() || !d.items[0].list()) fail<TypeError>("Invalid shape for image data, PyToCPP's matplotlib needs a table: a list of rows");
    a.rows = int(d.items.size()), a.columns = int(d.items[0].size());
    a.rgb = !d.items[0].items.empty() && d.items[0].items[0].list();
    if (a.rgb && !colors) fail<TypeError>("a table of numbers is needed");
    double most = 0;
    for (const Arg& row : d.items) {
      if (int(row.size()) != a.columns) fail("setting an array element with a sequence. The requested array has an inhomogeneous shape: all rows must have the same length");
      if (!a.rgb) { if (row.nums.empty()) for (const Arg& i : row.items) a.values.push_back(i.none() ? std::nan("") : i.n); else a.values.insert(a.values.end(), row.nums.begin(), row.nums.end()); continue; }
      for (const Arg& p : row.items) {
        if (p.nums.size() != 3 && p.nums.size() != 4) fail<TypeError>("Invalid shape for image data");
        for (int k = 0; k < 4; ++k) a.values.push_back(std::size_t(k) < p.nums.size() ? p.nums[std::size_t(k)] : -1), most = std::max(most, a.values.back());
      }
    }
    if (a.rgb) {                                            // 0..1 as floats, 0..255 as ints
      const double k = most > 1 ? 1 : 255;
      a.picture = {a.columns, a.rows, {}};
      for (double v : a.values) a.picture.rgba.push_back(v < 0 ? 255 : std::uint8_t(std::clamp(v * k, 0.0, 255.0)));
      a.values.clear();
    }
  }
  ArtistRef pcolormesh_(Args_ args, const KwArg& kw) {
    Call c("pcolormesh", {}, kw);
    if (args.size() != 1 && args.size() != 3) fail<TypeError>("pcolormesh() takes C, or X, Y and C");
    auto a = make<Artist>();
    grid_data(args.back(), *a, false);
    a->kind = Artist::Picture_, a->axes = this, a->z = 0, a->origin_top = false;
    double e[4] = {0, double(a->columns), 0, double(a->rows)};
    if (args.size() == 3) for (int k = 0; k < 2; ++k) {
      const Arg& g = args[std::size_t(k)];
      const std::vector<double> v = !g.items.empty() && g.items[0].list() ? fail<TypeError>("PyToCPP's matplotlib needs flat X and Y in pcolormesh()"), std::vector<double>{} : g.nums;
      const std::size_t n = std::size_t(k ? a->rows : a->columns);
      if (v.size() != n && v.size() != n + 1) fail<TypeError>("Dimensions of C should be one smaller than X and Y, or the same");
      const double step = v.size() > 1 ? (v.back() - v.front()) / double(v.size() - 1) : 1;
      for (std::size_t i = 1; i < v.size(); ++i) if (std::fabs(v[i] - v[i - 1] - step) > std::fabs(step) * 1e-6) fail("PyToCPP's matplotlib needs evenly spaced X and Y in pcolormesh()");
      const double half = v.size() == n ? step / 2 : 0;
      e[2 * k] = v.front() - half, e[2 * k + 1] = v.back() + half;
    }
    for (int i = 0; i < 4; ++i) a->extent[i] = e[i];
    norm(c, *a), c.only("shading", {"flat", "nearest", "auto"}), common(c, *a), c.end();
    a->sticky_x = {e[0], e[1]}, a->sticky_y = {e[2], e[3]};
    return artists.push_back(a), a;
  }
  void box_style(const Arg& given, Artist& a) {
    if (given.none()) return;
    Call c("bbox", {}, names_of(given));
    a.boxed = true, a.box_face = settings().cycle[0], a.box_edge = Color{};
    std::string style = c.str("boxstyle", "square");
    if (const auto p = style.find("pad="); p != std::string::npos) a.box_pad = std::strtod(style.c_str() + p + 4, nullptr);
    style = style.substr(0, style.find(','));
    if (style != "round" && style != "square") fail("PyToCPP's matplotlib has only the box styles 'round' and 'square', not '" + style + "'");
    a.box_round = style == "round";
    if (const Arg k = c.take("color"); !k.none()) a.box_face = a.box_edge = color_of(k);
    if (const Arg k = c.take("facecolor"); !k.none()) a.box_face = color_of(k);
    if (const Arg k = c.take("edgecolor"); !k.none()) a.box_edge = color_of(k);
    const double alpha = c.num("alpha", -1);
    a.box_face = faded(a.box_face, alpha), a.box_edge = faded(a.box_edge, alpha), a.width = c.num("linewidth", 1);
    if (c.has("pad")) a.box_pad = c.num("pad", 4) / a.style.size;
    c.end();
  }
  ArtistRef text_(Args_ args, const KwArg& kw) {
    Call c("text", args, kw, {"x", "y", "s", "fontdict"});
    auto a = make<Artist>();
    a->kind = Artist::Words, a->axes = this, a->z = 3, a->clipped = false, a->limits = false;
    a->x = x.values(c.need("x")), a->y = y.values(c.need("y")), a->style.size = settings().font;
    const Arg s = c.need("s");
    a->text = s.text() ? s.s : s.number() ? (c.set("label", s), label_of(c)) : (fail<TypeError>("PyToCPP: text() needs a str"), "");
    if (const Arg d = c.take("fontdict"); !d.none()) { Call f("fontdict", {}, names_of(d)); text_style(f, a->style), f.end(); }
    const Arg box = c.take("bbox");
    text_style(c, a->style), box_style(box, *a), common(c, *a), c.end();
    return artists.push_back(a), a;
  }
  ArtistRef annotate_(Args_ args, const KwArg& kw) {
    Call c("annotate", args, kw, {"text", "xy", "xytext"});
    auto a = make<Artist>();
    a->kind = Artist::Words, a->axes = this, a->z = 3, a->clipped = false, a->limits = false, a->style.size = settings().font;
    a->text = c.need("text").s;
    const Arg xy = c.need("xy"), at = c.take("xytext");
    if (xy.size() != 2) fail("xy must have two items");
    a->tx = x.values(xy.at(0))[0], a->ty = y.values(xy.at(1))[0], a->x = {a->tx}, a->y = {a->ty};
    const std::string from = c.str("xycoords", "data"), to = c.str("textcoords", from);
    if (from != "data") fail("PyToCPP's matplotlib supports only xycoords='data'");
    if (!at.none()) {
      if (to == "offset points") a->points_x = at.nums.at(0), a->points_y = at.nums.at(1);
      else if (to == "data") a->x = x.values(at.at(0)), a->y = y.values(at.at(1));
      else if (to == "axes fraction") a->x = {at.nums.at(0)}, a->y = {at.nums.at(1)}, a->across = 'b';
      else fail("PyToCPP's matplotlib supports the textcoords 'data', 'offset points' and 'axes fraction', not '" + to + "'");
    }
    if (const Arg p = c.take("arrowprops"); !p.none()) {
      Call w("arrowprops", {}, names_of(p));
      a->arrow = true, a->arrow_style = w.str("arrowstyle", "");
      if (a->arrow_style.empty()) a->arrow_color = settings().cycle[0], a->box_edge = Color{}, a->points_y += 0;
      a->arrow_width = w.num("linewidth", 1), w.only("connectionstyle", {"arc3", "arc3,rad=0", "arc3,rad=0.0"});
      if (a->arrow_style.empty()) a->shrink = w.num("shrink", 0), a->thick = w.num("width", 4), a->head_width = w.num("headwidth", 12), a->head_length = w.num("headlength", 12);
      if (const Arg k = w.take("color"); !k.none()) a->arrow_color = color_of(k);
      if (const Arg k = w.take("facecolor"); !k.none()) a->arrow_color = color_of(k);
      if (const Arg k = w.take("edgecolor"); !k.none()) a->box_edge = color_of(k);
      a->arrow_color = faded(a->arrow_color, w.num("alpha", -1)), w.end();
      if (a->arrow_style != "" && a->arrow_style != "->" && a->arrow_style != "-|>" && a->arrow_style != "-") fail("PyToCPP's matplotlib has the arrow styles '-', '->' and '-|>', not '" + a->arrow_style + "'");
    }
    const Arg box = c.take("bbox");
    text_style(c, a->style), box_style(box, *a), common(c, *a), c.end();
    return artists.push_back(a), a;
  }
  Artists label_bars(const Artists& bars, const KwArg& kw, const Arg& given) {
    Call c("bar_label", {}, kw);
    const Arg labels = given.none() ? c.take("labels") : given;
    const std::string format = c.str("fmt", "%g"), where = c.str("label_type", "edge");
    const double pad = c.num("padding", 0);
    TextStyle st;
    st.size = settings().font, text_style(c, st), c.end();
    std::vector<ArtistRef> made;
    std::size_t i = 0;
    for (const auto& b : bars) {
      const Box r = b->bounds();
      const bool flat = !b->sticky_x.empty();
      const double base = flat ? b->sticky_x[0] : b->sticky_y.empty() ? 0 : b->sticky_y[0], end = flat ? (r.x1 == base ? r.x0 : r.x1) : r.y1 == base ? r.y0 : r.y1, v = end - base;
      auto t = make<Artist>();
      t->kind = Artist::Words, t->axes = this, t->z = 3, t->clipped = false, t->limits = false, t->style = st;
      const double sign = v < 0 ? -1 : 1, at = where == "center" ? (base + end) / 2 : end + sign * b->error;
      t->x = {flat ? at : (r.x0 + r.x1) / 2}, t->y = {flat ? (r.y0 + r.y1) / 2 : at};
      if (where == "center") t->style.ha = t->style.va = "center";
      else if (flat) t->style.ha = sign < 0 ? "right" : "left", t->style.va = "center", t->points_x = sign * pad;
      else t->style.ha = "center", t->style.va = sign < 0 ? "top" : "bottom", t->points_y = sign * pad;
      const double shown = where == "center" ? v : end;
      if (!labels.none()) t->text = i < labels.size() ? labels.at(i).s : "";
      else if (format.find('{') != std::string::npos) t->text = Str(format).format(Any(shown)).to_std();
      else t->text = str(mod(Str(format), Any(shown))).to_std();
      ++i, artists.push_back(t), made.push_back(t);
    }
    return list(made);
  }

  // ---- Titles, limits, ticks -----------------------------------------------------------------------------------
  ArtistRef title_(Args_ args, const KwArg& kw) {
    Call c("set_title", args, kw, {"label", "fontdict", "loc", "pad"});
    const Arg s = c.need("label");
    const Arg dict = c.take("fontdict");
    const std::string loc = c.str("loc", "center");
    const int i = loc == "left" ? 0 : loc == "right" ? 2 : loc == "center" ? 1 : (fail("'" + loc + "' is not a valid location"), 0);
    titles[i] = s.text() ? s.s : (c.set("label", s), label_of(c)), title_pad = c.num("pad", title_pad);
    if (!dict.none()) { Call f("fontdict", {}, names_of(dict)); text_style(f, title_styles[i]), f.end(); }
    text_style(c, title_styles[i]), c.end();
    return make<Artist>();
  }
  ArtistRef label_(char which, Args_ args, const KwArg& kw) {
    Call c(std::string("set_") + which + "label", args, kw, {which == 'x' ? "xlabel" : "ylabel", "fontdict", "labelpad"});
    Axis& a = axis_of(which);
    const Arg s = c.need(which == 'x' ? "xlabel" : "ylabel");
    const Arg dict = c.take("fontdict");
    a.label = s.text() ? s.s : (c.set("label", s), label_of(c)), a.pad = c.num("labelpad", a.pad);
    a.label_style.rotation = which == 'x' ? 0 : 90, a.label_style.ha = "center", a.label_style.va = which == 'x' ? "top" : "bottom";
    if (bar_of) a.label_style.va = which == 'x' ? "top" : "top";
    if (const std::string loc = c.str("loc", "center"); loc != "center") fail("PyToCPP's matplotlib supports only loc='center' here");
    if (!dict.none()) { Call f("fontdict", {}, names_of(dict)); text_style(f, a.label_style), f.end(); }
    text_style(c, a.label_style), c.end();
    return make<Artist>();
  }
  void limit_(char which, Args_ args, const KwArg& kw) {
    Call c(std::string("set_") + which + "lim", args, kw, which == 'x' ? std::initializer_list<const char*>{"left", "right"} : std::initializer_list<const char*>{"bottom", "top"});
    Axis& a = axis_of(which);
    Arg one = c.take(which == 'x' ? "left" : "bottom"), two = c.take(which == 'x' ? "right" : "top");
    if (const Arg k = c.take(which == 'x' ? "xmin" : "ymin"); !k.none()) one = k;
    if (const Arg k = c.take(which == 'x' ? "xmax" : "ymax"); !k.none()) two = k;
    c.end();
    if (one.list()) { const Arg both = one; if (both.size() != 2) fail("limits need two numbers"); one = both.at(0), two = both.at(1); }
    update();
    double lo = a.inverted ? a.hi : a.lo, hi = a.inverted ? a.lo : a.hi;
    if (!one.none()) lo = a.values(one)[0];
    if (!two.none()) hi = a.values(two)[0];
    if (!std::isfinite(lo) || !std::isfinite(hi)) fail("Axis limits cannot be NaN or Inf");
    if (lo == hi) { const double k = lo == 0 ? 0.05 : std::fabs(lo) * 0.05; lo -= k, hi += k; }
    if (a.log && (lo <= 0 || hi <= 0)) { if (lo <= 0) lo = a.inverted ? a.hi : a.lo; if (hi <= 0) hi = a.inverted ? a.lo : a.hi; }
    for (Axes* o : which == 'x' ? same_x : same_y) { Axis& b = o->axis_of(which); b.automatic = false, b.inverted = lo > hi, b.lo = std::min(lo, hi), b.hi = std::max(lo, hi); }
  }
  Tuple<double, double> limits_of(char which) { update(); const Axis& a = axis_of(which); return {a.inverted ? a.hi : a.lo, a.inverted ? a.lo : a.hi}; }
  void scale_(char which, Args_ args, const KwArg& kw) {
    Call c(std::string("set_") + which + "scale", args, kw, {"value"});
    const std::string s = c.need("value").s;
    if (const double base = c.num("base", 10); base != 10) fail("PyToCPP's matplotlib supports only base 10 on log axes");
    c.end();
    if (s != "log" && s != "linear") fail("PyToCPP's matplotlib has the scales 'linear' and 'log', not '" + s + "'");
    for (Axes* o : which == 'x' ? same_x : same_y) o->axis_of(which).log = s == "log";
  }
  Artists log_plot(Args_ args, const KwArg& kw, bool lx, bool ly) {
    Artists out = plot_(args, kw);
    if (lx) for (Axes* o : same_x) o->x.log = true;
    if (ly) for (Axes* o : same_y) o->y.log = true;
    return out;
  }
  void ticks_(char which, Args_ args, const KwArg& kw) {
    Call c(std::string(1, which) + "ticks", args, kw, {"ticks", "labels"});
    Axis& a = axis_of(which);
    const Arg at = c.take("ticks"), labels = c.take("labels");
    if (c.flag("minor", false)) fail("PyToCPP's matplotlib does not support minor=True here");
    if (!at.none()) {
      a.at = a.values(at), a.fixed = true, a.named = false;
      if (a.at.empty()) a.texts.clear();
      else if (!a.log) {                                    // the limits grow to show all ticks
        update();
        const auto [lo, hi] = std::minmax_element(a.at.begin(), a.at.end());
        if (*lo < a.lo || *hi > a.hi) { const double l = std::min(a.lo, *lo), h = std::max(a.hi, *hi); for (Axes* o : which == 'x' ? same_x : same_y) o->axis_of(which).lo = l, o->axis_of(which).hi = h, o->axis_of(which).automatic = false; }
      }
    }
    if (!labels.none()) names_for(a, labels, !at.none());
    tick_text(c, a), c.end();
  }
  void names_for(Axis& a, const Arg& labels, bool exact) {
    std::vector<std::string> out;
    for (std::size_t i = 0; i < labels.size(); ++i) {
      const Arg v = labels.at(i);
      Call c("ticks", {}, KwArg::make());
      out.push_back(v.text() ? v.s : v.number() ? (c.set("label", v), label_of(c)) : cast<ArtistRef>(v.obj)->text);
    }
    if (out.empty()) { a.no_text = true; return; }
    if (!a.fixed) { update(); a.at = Axis::nice(a.lo, a.hi, 9, a.integers), a.fixed = true; }
    if (exact || out.size() != a.at.size()) if (out.size() != a.at.size()) fail("The number of FixedLocator locations (" + std::to_string(a.at.size()) + "), usually from a call to set_ticks, does not match the number of labels (" + std::to_string(out.size()) + ").");
    a.texts = out, a.named = true, a.no_text = false;
  }
  static void tick_text(Call& c, Axis& a) {
    a.tick_style.ha = a.horizontal ? (a.tick_style.ha == "left" ? "center" : a.tick_style.ha) : a.tick_style.ha == "left" ? "right" : a.tick_style.ha;
    a.tick_style.va = a.horizontal ? "top" : a.tick_style.va == "baseline" ? "center_baseline" : a.tick_style.va;
    text_style(c, a.tick_style);
  }
  void tick_labels_(char which, Args_ args, const KwArg& kw) {
    Call c(std::string("set_") + which + "ticklabels", args, kw, {"labels"});
    names_for(axis_of(which), c.need("labels"), true), tick_text(c, axis_of(which)), c.end();
  }
  void tick_params_(Args_ args, const KwArg& kw) {
    Call c("tick_params", args, kw, {"axis"});
    const std::string which = c.str("axis", "both"), kind = c.str("which", "major");
    const Arg size = c.take("labelsize"), rotation = c.take("labelrotation"), turn = c.take("rotation"), color = c.take("colors"), text = c.take("labelcolor"), mark = c.take("color"), direction = c.take("direction"),
              length = c.take("length"), width = c.take("width"), pad = c.take("pad");
    const bool bottom = c.flag("bottom", true), left = c.flag("left", true), tb = c.flag("labelbottom", true), tl = c.flag("labelleft", true);
    if (c.flag("top", false) || c.flag("right", false) || c.flag("labeltop", false) || c.flag("labelright", false)) fail("PyToCPP's matplotlib does not draw ticks on both sides");
    c.end();
    if (kind == "minor") fail("PyToCPP's matplotlib does not support tick_params(which='minor')");
    for (Axis* a : {&x, &y}) {
      if (which != "both" && which != (a == &x ? "x" : "y")) continue;
      if (!size.none()) a->tick_style.size = font_size(size, 10);
      if (!rotation.none()) a->tick_style.rotation = rotation.n;
      if (!turn.none()) a->tick_style.rotation = turn.n;
      if (!color.none()) a->tick_color = a->tick_style.color = color_of(color);
      if (!text.none()) a->tick_style.color = color_of(text);
      if (!mark.none()) a->tick_color = color_of(mark);
      if (!direction.none()) a->direction = direction.s == "in" ? -1 : direction.s == "inout" ? 0 : 1;
      if (!length.none()) a->length = length.n;
      if (!width.none()) a->tick_width = width.n;
      if (!pad.none()) a->tick_pad = pad.n;
      if (!(a == &x ? bottom : left)) a->marks = false;
      if (!(a == &x ? tb : tl)) a->no_text = true;
    }
  }
  void grid_(Args_ args, const KwArg& kw) {
    Call c("grid", args, kw, {"visible", "which", "axis"});
    const Arg on = c.take("visible");
    const std::string which = c.str("which", "major"), axis = c.str("axis", "both");
    const Arg color = c.take("color"), style = c.take("linestyle"), width = c.take("linewidth"), alpha = c.take("alpha");
    c.only("zorder", {}), c.end();
    const bool styled = !color.none() || !style.none() || !width.none() || !alpha.none();
    for (Axis* a : {&x, &y}) {
      if (axis != "both" && axis != (a == &x ? "x" : "y")) continue;
      const bool now = on.none() ? styled || !a->grid : on.n != 0;
      if (which != "minor") a->grid = now;
      if (which != "major") a->minor_grid = now;
      if (!color.none()) a->grid_color = color_of(color);
      if (!width.none()) a->grid_width = width.n;
      if (!alpha.none()) a->grid_alpha = alpha.n;
      if (bool shown; !style.none()) a->grid_dash = dashes_of(style, shown);
    }
  }
  Tuple<double, double, double, double> axis_(Args_ args, const KwArg& kw) {
    Call c("axis", args, kw, {"arg"});
    const Arg a = c.take("arg");
    c.end();
    if (a.text()) {
      if (a.s == "off") frame = false, x.shown = y.shown = false, patch = false;
      else if (a.s == "on") frame = true, x.shown = y.shown = true, patch = true;
      else if (a.s == "equal" || a.s == "scaled" || a.s == "image") { equal = true; if (a.s == "equal") equal_limits = true; }
      else if (a.s == "square") equal = true;
      else if (a.s == "tight") x.margin = y.margin = 0;
      else if (a.s == "auto") equal = equal_limits = false, x.automatic = y.automatic = true;
      else fail("Unrecognized string '" + a.s + "' to axis; try 'on' or 'off'");
    } else if (a.kind == Arg::Bool) { frame = x.shown = y.shown = patch = a.n != 0; }
    else if (a.list()) {
      if (a.nums.size() != 4) fail<TypeError>("The first argument to axis() must be an iterable of the form [xmin, xmax, ymin, ymax]");
      limit_('x', {Arg::of(a.nums[0]), Arg::of(a.nums[1])}, KwArg::make()), limit_('y', {Arg::of(a.nums[2]), Arg::of(a.nums[3])}, KwArg::make());
    }
    const auto p = limits_of('x'), q = limits_of('y');
    return {py::get<0>(p), py::get<1>(p), py::get<0>(q), py::get<1>(q)};
  }
  bool equal_limits = false;                                // the limits grow instead of the box shrinking
  void aspect_(Args_ args, const KwArg& kw) {
    Call c("set_aspect", args, kw, {"aspect", "adjustable"});
    const Arg a = c.need("aspect");
    const std::string how = c.str("adjustable", "box");
    c.end();
    if (a.s != "equal" && a.s != "auto" && a.n != 1) fail("PyToCPP's matplotlib supports the aspects 'equal' and 'auto'");
    equal = a.s != "auto", equal_limits = equal && how == "datalim";
  }
  void margins_(Args_ args, const KwArg& kw) {
    if (args.size() == 1) args.push_back(args[0]);
    Call c("margins", args, kw, {"x", "y"});
    x.margin = c.num("x", x.margin), y.margin = c.num("y", y.margin), c.end();
  }
  void set_(const KwArg& kw) {
    static const std::map<std::string, void (*)(Axes&, const Args_&)> all = {
        {"title", [](Axes& a, const Args_& v) { a.title_(v, KwArg::make()); }}, {"xlabel", [](Axes& a, const Args_& v) { a.label_('x', v, KwArg::make()); }}, {"ylabel", [](Axes& a, const Args_& v) { a.label_('y', v, KwArg::make()); }},
        {"xlim", [](Axes& a, const Args_& v) { a.limit_('x', v, KwArg::make()); }}, {"ylim", [](Axes& a, const Args_& v) { a.limit_('y', v, KwArg::make()); }}, {"xticks", [](Axes& a, const Args_& v) { a.ticks_('x', v, KwArg::make()); }},
        {"yticks", [](Axes& a, const Args_& v) { a.ticks_('y', v, KwArg::make()); }}, {"xscale", [](Axes& a, const Args_& v) { a.scale_('x', v, KwArg::make()); }}, {"yscale", [](Axes& a, const Args_& v) { a.scale_('y', v, KwArg::make()); }},
        {"xticklabels", [](Axes& a, const Args_& v) { a.tick_labels_('x', v, KwArg::make()); }}, {"yticklabels", [](Axes& a, const Args_& v) { a.tick_labels_('y', v, KwArg::make()); }}, {"aspect", [](Axes& a, const Args_& v) { a.aspect_(v, KwArg::make()); }},
        {"facecolor", [](Axes& a, const Args_& v) { a.face = color_of(v[0]); }}};
    for (const auto& [k, v] : kw.items()) {
      const auto it = all.find(k.to_std());
      if (it == all.end()) fail<AttributeError>("Axes.set() got an unexpected keyword argument '" + k.to_std() + "', or PyToCPP's matplotlib does not support it");
      it->second(*this, {read(v)});
    }
  }
  void legend_on(Args_ args, const KwArg& kw) {
    Call c("legend", {}, kw);
    Arg handles = c.take("handles"), labels = c.take("labels");
    if (args.size() == 1) labels = args[0];
    if (args.size() >= 2) handles = args[0], labels = args[1];
    Legend l;
    l.on = true, l.loc = c.str("loc", "best"), l.title = c.str("title", ""), l.frame = c.flag("frameon", true), l.columns = int(c.num("ncol", c.num("ncols", 1)));
    l.alpha = c.num("framealpha", 0.8), l.size = font_size(c.take("fontsize"), settings().legend ? settings().legend : settings().font), l.title_size = font_size(c.take("title_fontsize"), settings().font);
    if (const Arg k = c.take("facecolor"); !k.none()) l.face = color_of(k); else l.face = face;
    if (const Arg k = c.take("edgecolor"); !k.none()) l.edge = color_of(k);
    if (const Arg b = c.take("bbox_to_anchor"); !b.none()) { if (b.nums.size() < 2) fail("bbox_to_anchor needs two numbers"); l.anchored = true, l.anchor_x = b.nums[0], l.anchor_y = b.nums[1]; }
    c.only("shadow", {"False"}), c.only("fancybox", {"True"}), c.end();
    static const std::set<std::string> places = {"best", "upper right", "upper left", "lower left", "lower right", "right", "center left", "center right", "lower center", "upper center", "center"};
    if (!places.contains(l.loc)) fail("'" + l.loc + "' is not a valid value for loc");
    if (!handles.none()) for (std::size_t i = 0; i < handles.items.size(); ++i) {
      const Arg h = handles.items[i].list() ? handles.items[i].items.at(0) : handles.items[i];
      auto a = cast<ArtistRef>(h.obj);
      l.rows.push_back({a, labels.none() ? a->label : labels.at(i).s});
    } else {
      std::size_t k = 0;
      std::vector<Axes*> from{this};
      for (Axes* o : from) for (const auto& a : o->artists) {
        if (a->kind == Artist::Words || a->kind == Artist::Picture_) continue;
        if (labels.none()) { if (!a->label.empty() && a->label[0] != '_') l.rows.push_back({a, a->label}); }
        else if (k < labels.size()) l.rows.push_back({a, labels.at(k++).s});
      }
      std::stable_sort(l.rows.begin(), l.rows.end(), [](const auto& p, const auto& q) { return p.first->container < q.first->container; });
    }
    legend_ = l;
  }
  void clear() {
    Figure* f = figure;
    artists.clear(), legend_ = {}, next_line = next_patch = 0;
    for (std::string& t : titles) t.clear();
    const bool xs = x.shown, ys = y.shown;
    Axes fresh(f);
    x = fresh.x, y = fresh.y, x.shown = xs, y.shown = ys, frame = true, equal = false;
  }

  // ---- Limits from the data ------------------------------------------------------------------------------------------
  void update() { limits('x'), limits('y'); }
  void limits(char which) {
    const bool h = which == 'x';
    auto& group = h ? same_x : same_y;
    Axis& mine = axis_of(which);
    bool automatic = false;
    for (Axes* o : group) automatic |= o->axis_of(which).automatic;
    if (!automatic) return;
    double lo = 1e300, hi = -1e300, small = 1e300;
    std::vector<double> sticky;
    bool any = false;
    const bool log = mine.log;
    const auto take = [&](double v) { if (std::isfinite(v) && (!log || v > 0)) lo = std::min(lo, v), hi = std::max(hi, v); if (v > 0) small = std::min(small, v); };
    for (Axes* o : group) for (const auto& a : o->artists) {
      if (a->across == 'b' || a->across == 'f' || a->across == which || !a->limits) continue;
      any = true;
      if (a->kind == Artist::Line || a->kind == Artist::Points || a->kind == Artist::Words) for (double v : h ? a->x : a->y) take(v);
      else if (a->kind == Artist::Shapes) for (const Shape& s : a->shapes) for (Pt p : s.path.pts) take(h ? p.x : p.y);
      else take(a->extent[h ? 0 : 2]), take(a->extent[h ? 1 : 3]);
      const auto& st = h ? a->sticky_x : a->sticky_y;
      sticky.insert(sticky.end(), st.begin(), st.end());
    }
    if (!any) lo = log ? 0.1 : 0, hi = 1;
    else {
      if (lo > hi) lo = log ? 1 : -0.05, hi = log ? 10 : 0.05;
      if (lo == hi) { if (log) lo /= 10, hi *= 10; else { const double k = lo == 0 ? 0.05 : std::fabs(lo) * 0.05; lo -= k, hi += k; } }
      const double d0 = lo, d1 = hi, tol = 1e-5 * std::fabs(hi - lo);
      if (log) { const double k = std::pow(hi / lo, mine.margin); lo /= k, hi *= k; }
      else { const double k = (hi - lo) * mine.margin; lo -= k, hi += k; }
      for (double s : sticky) {
        if (log && s <= 0) continue;
        if (s <= d0 + tol) lo = std::max(lo, std::min(s, d0));
        if (s >= d1 - tol) hi = std::min(hi, std::max(s, d1));
      }
    }
    for (Axes* o : group) { Axis& a = o->axis_of(which); if (a.automatic) a.lo = lo, a.hi = hi; }
  }

  // ---- Drawing --------------------------------------------------------------------------------------------------------------
  Box cell_box() const;                                     // in parts of the figure
  Box pixel_box(const Canvas& c) {                          // after colorbars and the aspect
    Box b = cell_box();
    for (const Axes* bar : bars) {
      if (bar->bar_flat) b.y0 += (bar->bar_part + bar->bar_pad) * b.h(); else b.x1 -= (bar->bar_part + bar->bar_pad) * b.w();
    }
    if (bar_of) {
      Box p = bar_of->cell_box();
      for (const Axes* other : bar_of->bars) { if (other == this) break; (other->bar_flat ? p.y0 : p.x1) += (other->bar_flat ? 1 : -1) * (other->bar_part + other->bar_pad) * (other->bar_flat ? p.h() : p.w()); }
      if (bar_flat) { const double cut = p.w() * (1 - bar_shrink) / 2; p.y1 = p.y0 + bar_part * p.h(), p.x0 += cut, p.x1 -= cut; }
      else { const double cut = p.h() * (1 - bar_shrink) / 2; p.x0 = p.x1 - bar_part * p.w(), p.y0 += cut, p.y1 -= cut; }
      b = p;
    }
    b = {b.x0 * c.width, b.y0 * c.height, b.x1 * c.width, b.y1 * c.height};
    if (bar_of) { if (bar_flat) b.y0 = b.y1 - std::min(b.h(), b.w() / bar_aspect); else b.x1 = b.x0 + std::min(b.w(), b.h() / bar_aspect); }
    if (equal) {
      const double sx = b.w() / (x.hi - x.lo), sy = b.h() / (y.hi - y.lo);
      if (equal_limits) {
        Axis& a = sx > sy ? x : y;
        const double k = sx > sy ? sx / sy : sy / sx, m = (a.lo + a.hi) / 2, half = (a.hi - a.lo) / 2 * k;
        a.lo = m - half, a.hi = m + half;
      } else if (sx > sy) { const double w = sy * (x.hi - x.lo), at = bars.empty() ? 0.5 : 1; b.x0 += (b.w() - w) * at, b.x1 = b.x0 + w; }
      else { const double t = sx * (y.hi - y.lo); b.y0 += (b.h() - t) / 2, b.y1 = b.y0 + t; }
    }
    return b;
  }
  Box box_;                                                 // of the last drawing, in pixels
  double px(double v) const { const double t = x.place(v); return box_.x0 + (x.inverted ? 1 - t : t) * box_.w(); }
  double py(double v) const { const double t = y.place(v); return box_.y0 + (y.inverted ? 1 - t : t) * box_.h(); }
  Pt pixel(const Canvas& c, char across, Pt p) const {
    if (across == 'f') return {p.x * c.width, p.y * c.height};
    return {across == 'x' || across == 'b' ? box_.x0 + p.x * box_.w() : px(p.x), across == 'y' || across == 'b' ? box_.y0 + p.y * box_.h() : py(p.y)};
  }
  void draw(Canvas& c) {
    if (!visible) return;
    box_ = pixel_box(c);
    if (patch && !twin) c.draw(Path::rect(box_.x0, box_.y0, box_.x1, box_.y1), face, {}, nullptr);
    std::vector<std::pair<double, std::function<void()>>> all;
    for (const auto& a : artists) if (a->visible) all.push_back({a->z, [&, p = a.get()] { p->draw(c, *this, p->clipped ? &box_ : nullptr); }});
    Box x_words, y_words;
    if (bar_for) all.push_back({0, [&] { gradient(c); }});
    if (y.shown) all.push_back({1.5, [&] { draw_axis(c, y); }});
    if (x.shown) all.push_back({1.5, [&] { draw_axis(c, x); }});
    if (frame) all.push_back({2.5, [&] { spines(c); }});
    std::stable_sort(all.begin(), all.end(), [](const auto& p, const auto& q) { return p.first < q.first; });
    for (auto& [z, f] : all) f();
    for (int i = 0; i < 3; ++i) if (!titles[i].empty()) write(c, titles[i], title_styles[i], box_.x0 + box_.w() * i / 2, box_.y1 + c.pt(title_pad));
    if (legend_.on) draw_legend(c);
  }
  void gradient(Canvas& c) {
    Picture p{bar_flat ? 256 : 1, bar_flat ? 1 : 256, {}};
    for (int i = 0; i < 256; ++i) {
      const Color k = faded(color_in(bar_for->map, (bar_flat ? i + 0.5 : 255.5 - i) / 256), bar_for->alpha);
      for (double v : {k.r, k.g, k.b, k.a}) p.rgba.push_back(std::uint8_t(v * 255 + 0.5));
    }
    c.image(p, box_, nullptr, false);
  }
  void spines(Canvas& c) {
    const Pt e[4][2] = {{{box_.x0, box_.y0}, {box_.x0, box_.y1}}, {{box_.x1, box_.y0}, {box_.x1, box_.y1}}, {{box_.x0, box_.y0}, {box_.x1, box_.y0}}, {{box_.x0, box_.y1}, {box_.x1, box_.y1}}};
    for (int i = 0; i < 4; ++i) {
      const Spine& s = *spines_->all[std::size_t(i)];
      if (!s.visible) continue;
      Path p;
      p.move(e[i][0].x, e[i][0].y), p.line(e[i][1].x, e[i][1].y);
      c.draw(p, {0, 0, 0, 0}, {c.pt(s.width), s.color, {}, Cap::Square, Join::Miter}, nullptr);
    }
  }
  void draw_axis(Canvas& c, Axis& a) {
    const bool h = a.horizontal;
    const std::vector<Tick> ticks = a.ticks(h ? box_.w() : box_.h(), c.dpi);
    const auto at = [&](double v) { return h ? px(v) : py(v); };
    for (const Tick& t : ticks) {
      if (!(t.minor ? a.minor_grid : a.grid)) continue;
      Path p;
      if (h) p.move(at(t.at), box_.y0), p.line(at(t.at), box_.y1); else p.move(box_.x0, at(t.at)), p.line(box_.x1, at(t.at));
      Pen pen{c.pt(a.grid_width), faded(a.grid_color, a.grid_alpha), {}, a.grid_dash.empty() ? Cap::Square : Cap::Butt, Join::Round};
      for (double d : a.grid_dash) pen.dash.push_back(d * pen.width);
      c.draw(p, {0, 0, 0, 0}, pen, &box_);
    }
    const double sign = a.far ? 1 : -1, edge = h ? (a.far ? box_.y1 : box_.y0) : a.far ? box_.x1 : box_.x0;
    Box words = box_;
    const auto style = [&] { TextStyle s = a.tick_style; if (h) { if (s.ha == "left") s.ha = "center"; if (s.va == "baseline") s.va = a.far ? "bottom" : "top"; } else { if (s.ha == "left") s.ha = a.far ? "left" : "right"; if (s.va == "baseline") s.va = "center_baseline"; } return s; }();
    for (const Tick& t : ticks) {
      const double len = c.pt(t.minor ? a.length * 2 / 3.5 : a.length), out = a.direction == 1 ? len : a.direction == 0 ? len / 2 : 0, in = a.direction == 1 ? 0 : a.direction == 0 ? len / 2 : len;
      if (a.marks) {
        Path p;
        if (h) p.move(at(t.at), edge - sign * in), p.line(at(t.at), edge + sign * out); else p.move(edge - sign * in, at(t.at)), p.line(edge + sign * out, at(t.at));
        c.draw(p, {0, 0, 0, 0}, {c.pt(t.minor ? 0.6 : a.tick_width), a.tick_color, {}, Cap::Butt, Join::Miter}, nullptr);
      }
      if (t.text.empty()) { if (!t.minor) h ? words.add(at(t.at), edge + sign * out) : words.add(edge + sign * out, at(t.at)); continue; }
      const double away = edge + sign * ((a.marks ? (a.direction == 1 ? c.pt(a.length) : out) : a.direction == 1 ? c.pt(a.length) : 0) + c.pt(t.minor ? a.tick_pad - 0.1 : a.tick_pad));
      words.add(h ? write(c, t.text, style, at(t.at), away) : write(c, t.text, style, away, at(t.at)));
    }
    if (!a.offset.empty()) {
      TextStyle s = a.tick_style;
      s.rotation = 0, s.ha = h ? "right" : a.far ? "right" : "left", s.va = h ? "top" : "baseline";
      if (h) write(c, a.offset, s, box_.x1, words.y0 - c.pt(3)); else write(c, a.offset, s, a.far ? box_.x1 : box_.x0, box_.y1 + c.pt(3));
    }
    if (!a.label.empty()) {
      TextStyle s = a.label_style;
      if (h) write(c, a.label, s, (box_.x0 + box_.x1) / 2, words.y0 - c.pt(a.pad));
      else s.anchor = true, s.va = a.far ? "top" : "bottom", write(c, a.label, s, a.far ? words.x1 + c.pt(a.pad) : words.x0 - c.pt(a.pad), (box_.y0 + box_.y1) / 2);
    }
  }
  void draw_legend(Canvas& c) {
    const Legend& l = legend_;
    if (l.rows.empty()) return;
    const double f = c.pt(l.size), pad = 0.4 * f;
    TextStyle st;
    st.size = l.size;
    const Run lp = letters({'l', 'p'}, Face::Regular, f);
    const int n = int(l.rows.size()), columns = std::clamp(l.columns, 1, n);
    struct Item { double x, y, up, w; };                    // y: baseline from the top
    std::vector<Item> items;
    double left = pad, deep = 0, start = pad;
    TextStyle title = st;
    title.size = l.title_size;
    Box title_box;
    if (!l.title.empty()) { title_box = lay_out(c, l.title, title, 0, 0).box; start += title_box.h() + 0.5 * f; }
    for (int k = 0, i = 0; k < columns; ++k) {
      const int count = n / columns + (k < n % columns);
      double y = start, wide = 0;
      for (int j = 0; j < count; ++j, ++i) {
        const Run r = typeset(l.rows[std::size_t(i)].second, Face::Regular, f);
        const double lines = double(std::count(l.rows[std::size_t(i)].second.begin(), l.rows[std::size_t(i)].second.end(), '\n'));
        const double up = std::max({r.up, lp.up, 0.7 * f}), down = std::max(r.down, lp.down) + lines * (lp.up * 1.2 + lp.down);
        const double w = lay_out(c, l.rows[std::size_t(i)].second, st, 0, 0).box.w();
        items.push_back({left, y + up, up, w}), wide = std::max(wide, w), y += up + down + (j + 1 < count ? 0.5 * f : 0);
      }
      left += 2 * f + 0.8 * f + wide + (k + 1 < columns ? 2 * f : 0), deep = std::max(deep, y);
    }
    const double w = std::max(left, l.title.empty() ? 0 : title_box.w() + 2 * pad - pad) + pad, h = deep + pad;
    const auto place_at = [&](const std::string& loc) {
      Box b = box_;
      if (l.anchored) b = {box_.x0 + l.anchor_x * box_.w(), box_.y0 + l.anchor_y * box_.h(), box_.x0 + l.anchor_x * box_.w(), box_.y0 + l.anchor_y * box_.h()};
      const double gap = 0.5 * f;
      const double lx = loc.ends_with("left") ? b.x0 + gap : loc.ends_with("right") ? b.x1 - gap - w : (b.x0 + b.x1 - w) / 2;
      const double ly = loc.starts_with("upper") ? b.y1 - gap - h : loc.starts_with("lower") ? b.y0 + gap : (b.y0 + b.y1 - h) / 2;
      return Pt{lx, ly};
    };
    Pt at = place_at(l.loc == "best" ? "upper right" : l.loc);
    if (l.loc == "best") {
      std::vector<Pt> points;
      std::vector<Box> boxes;
      std::vector<std::vector<Pt>> lines;
      for (const auto& a : artists) {
        if (a->kind == Artist::Line || a->kind == Artist::Points) {
          std::vector<Pt> v;
          for (std::size_t i = 0; i < a->x.size(); ++i) v.push_back(pixel(c, a->across, {a->x[i], a->y[i]}));
          points.insert(points.end(), v.begin(), v.end());
          if (a->kind == Artist::Line) lines.push_back(std::move(v));
        } else if (a->kind == Artist::Shapes) for (const Shape& s : a->shapes) {
          const Path p = s.path.map([&](Pt q) { return pixel(c, a->across, q); });
          if (straight(p) && p.pts.size() == 4) { boxes.push_back(p.bounds()); continue; }
          for (Poly& q : flatten(p)) points.insert(points.end(), q.p.begin(), q.p.end()), lines.push_back(std::move(q.p));
        }
      }
      long best = -1;
      for (const char* loc : {"upper right", "upper left", "lower left", "lower right", "center right", "center left", "center right", "lower center", "upper center", "center"}) {
        const Pt p = place_at(loc);
        const Box b{p.x, p.y, p.x + w, p.y + h};
        long bad = 0;
        for (Pt q : points) bad += q.x > b.x0 && q.x < b.x1 && q.y > b.y0 && q.y < b.y1;
        for (const Box& q : boxes) bad += q.x0 < b.x1 && q.x1 > b.x0 && q.y0 < b.y1 && q.y1 > b.y0;
        for (const auto& v : lines) bad += crosses(v, b);
        if (best < 0 || bad < best) best = bad, at = p;
        if (bad == 0) break;
      }
    }
    if (l.frame) {
      const double r = 0.2 * f, x0 = at.x, y0 = at.y, x1 = at.x + w, y1 = at.y + h;
      Path p;
      p.move(x0 + r, y0), p.line(x1 - r, y0), p.quad({x1, y0}, {x1, y0 + r}), p.line(x1, y1 - r), p.quad({x1, y1}, {x1 - r, y1});
      p.line(x0 + r, y1), p.quad({x0, y1}, {x0, y1 - r}), p.line(x0, y0 + r), p.quad({x0, y0}, {x0 + r, y0}), p.close();
      c.draw(p, faded(l.face, l.alpha), {c.pt(1), faded(l.edge, l.alpha), {}, Cap::Butt, Join::Miter}, nullptr);
    }
    if (!l.title.empty()) title.ha = "center", title.va = "top", write(c, l.title, title, at.x + w / 2, at.y + h - pad);
    for (std::size_t i = 0; i < items.size(); ++i) {
      const Item& t = items[i];
      const double y = at.y + h - t.y;
      l.rows[i].first->legend_key(c, {at.x + t.x, y, at.x + t.x + 2 * f, y + 0.7 * f});
      TextStyle s = st;
      write(c, l.rows[i].second, s, at.x + t.x + 2.8 * f, y );
    }
  }
  static bool crosses(const std::vector<Pt>& v, const Box& b) {
    for (std::size_t i = 1; i < v.size(); ++i) {
      double t0 = 0, t1 = 1;
      const double dx = v[i].x - v[i - 1].x, dy = v[i].y - v[i - 1].y;
      bool in = std::isfinite(dx) && std::isfinite(dy);
      for (auto [p, q] : {std::pair{-dx, v[i - 1].x - b.x0}, std::pair{dx, b.x1 - v[i - 1].x}, std::pair{-dy, v[i - 1].y - b.y0}, std::pair{dy, b.y1 - v[i - 1].y}}) {
        if (p == 0) in &= q >= 0; else if (p < 0) t0 = std::max(t0, q / p); else t1 = std::min(t1, q / p);
      }
      if (in && t0 <= t1) return true;
    }
    return false;
  }
};
inline void Artist::remove() { if (axes) std::erase_if(axes->artists, [&](const ArtistRef& a) { return a.get() == this; }); }
inline void Artist::set(const KwArg& kw) {
  Call c("set", {}, kw);
  if (const Arg a = c.take("facecolor"); !a.none()) for (Shape& s : shapes) s.fill = color_of(a);
  if (const Arg a = c.take("edgecolor"); !a.none()) for (Shape& s : shapes) s.edge = color_of(a);
  if (const Arg a = c.take("color"); !a.none()) { color = style.color = color_of(a); for (Shape& s : shapes) s.fill = color; }
  if (const Arg a = c.take("linestyle"); !a.none()) dash = dashes_of(a, drawn);
  width = c.num("linewidth", width);
  if (kind == Words) style.size = font_size(c.take("fontsize"), style.size);
  Axes::common(c, *this), c.end();
}
inline void put_marker(Canvas& c, const Artist& a, Pt at, double size_pt) {
  bool filled;
  const Path m = marker_path(a.marker, c.pt(size_pt), filled);
  if (m.ops.empty()) return;
  Color face = a.face_auto ? a.color : a.face, edge = a.edge_auto ? a.color : a.edge;
  face = faded(face, a.alpha), edge = faded(edge, a.alpha);
  const bool dot = a.marker == ",";
  if (dynamic_cast<Pixels*>(&c)) at = {std::floor(at.x) + 0.5, std::floor(at.y) + 0.5};
  c.draw(m.shifted(at.x, at.y), filled ? face : Color{0, 0, 0, 0}, {dot ? 0 : c.pt(a.edge_width), edge, {}, Cap::Butt, a.marker == "o" || a.marker == "." ? Join::Round : Join::Miter}, nullptr, Snap::Off);
}
inline void Artist::draw(Canvas& c, Axes& a, const Box* clip) {
  const auto pen_of = [&](Color k) {
    Pen p{c.pt(width), faded(k, alpha), {}, dash.empty() ? cap : Cap::Butt, Join::Round};
    for (double d : dash) p.dash.push_back(d * p.width);
    return p;
  };
  if (kind == Line) {
    Path p;
    bool gap = true;
    for (std::size_t i = 0; i < x.size(); ++i) {
      const Pt q = a.pixel(c, across, {x[i], y[i]});
      if (!std::isfinite(q.x) || !std::isfinite(q.y)) { gap = true; continue; }
      gap ? p.move(q.x, q.y) : p.line(q.x, q.y), gap = false;
    }
    if (drawn && width > 0 && p.pts.size() > 1) c.draw(p, {0, 0, 0, 0}, pen_of(color), clip);
    if (!marker.empty()) for (Pt q : p.pts) if (!clip || (q.x >= clip->x0 - 1 && q.x <= clip->x1 + 1 && q.y >= clip->y0 - 1 && q.y <= clip->y1 + 1)) put_marker(c, *this, q, size);
  } else if (kind == Shapes) {
    for (const Shape& s : shapes) {
      Pen pen = s.edge.a > 0 ? pen_of(s.edge) : Pen{};
      pen.join = Join::Miter, pen.cap = Cap::Butt;
      c.draw(s.path.map([&](Pt p) { p = a.pixel(c, across, p); return Pt{std::isfinite(p.x) ? p.x : -1e5, std::isfinite(p.y) ? p.y : -1e5}; }), faded(s.fill, alpha), pen, clip);
    }
  } else if (kind == Points) {
    for (std::size_t i = 0; i < x.size(); ++i) {
      const Pt q = a.pixel(c, across, {x[i], y[i]});
      if (!std::isfinite(q.x) || !std::isfinite(q.y)) continue;
      const Color k = !values.empty() ? color_in(map, scaled(values[i])) : colors[i % colors.size()];
      bool filled;
      const Path m = marker_path(marker, c.pt(std::sqrt(sizes[i % sizes.size()])), filled);
      const Color e = edges.empty() ? k : edges[i % edges.size()];
      c.draw(m.shifted(q.x, q.y), filled ? faded(k, alpha) : Color{0, 0, 0, 0}, {c.pt(filled || width != 1 ? width : 1.5), faded(e, alpha), {}, Cap::Butt, Join::Round}, clip, Snap::Off);
    }
  } else if (kind == Picture_) {
    const Pt p = a.pixel(c, across, {extent[0], extent[2]}), q = a.pixel(c, across, {extent[1], extent[3]});
    Picture s = picture;
    if (!rgb) {
      s = {columns, rows, {}};
      s.rgba.reserve(values.size() * 4);
      std::array<Color, 257> table;
      for (int i = 0; i < 256; ++i) table[std::size_t(i)] = color_in(map, (i + 0.5) / 256);
      for (double v : values) {
        const double t = scaled(v);
        const Color k = std::isnan(t) ? Color{0, 0, 0, 0} : table[std::size_t(std::clamp(int(t * 256), 0, 255))];
        for (double w : {k.r, k.g, k.b, k.a}) s.rgba.push_back(std::uint8_t(w * 255 + 0.5));
      }
    }
    if (alpha >= 0) for (std::size_t i = 3; i < s.rgba.size(); i += 4) s.rgba[i] = std::uint8_t(s.rgba[i] * alpha);
    // Row 0 is at the top of the extent if origin is 'upper', at the bottom otherwise.
    const bool upside = origin_top ? p.y > q.y : p.y < q.y, mirror = q.x < p.x;
    if (upside || mirror) {
      Picture t = s;
      for (int r = 0; r < s.h; ++r) for (int k = 0; k < s.w; ++k)
        std::memcpy(&t.rgba[std::size_t(r * s.w + k) * 4], &s.rgba[std::size_t((upside ? s.h - 1 - r : r) * s.w + (mirror ? s.w - 1 - k : k)) * 4], 4);
      s = std::move(t);
    }
    c.image(s, {std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y)}, clip, true);
  } else {
    if (text.empty() && !arrow) return;
    Pt at = a.pixel(c, across, {this->x.at(0), this->y.at(0)});
    if (!std::isfinite(at.x) || !std::isfinite(at.y)) return;
    at.x += c.pt(points_x), at.y += c.pt(points_y);
    TextStyle s = style;
    s.color = faded(s.color, alpha);
    Box b = lay_out(c, text.empty() ? " " : text, s, at.x, at.y).box;
    const double pad = boxed ? box_pad * c.pt(style.size) : 0;
    const Box o{b.x0 - pad, b.y0 - pad, b.x1 + pad, b.y1 + pad};
    if (arrow) {
      const Pt to = a.pixel(c, 0, {tx, ty});
      const Pt from = text.empty() ? at : Pt{(o.x0 + o.x1) / 2, (o.y0 + o.y1) / 2};
      const double dx = to.x - from.x, dy = to.y - from.y, len = std::hypot(dx, dy);
      if (len > 1e-6) {
        const double ux = dx / len, uy = dy / len;
        const double leave = text.empty() ? 0 : std::min(ux ? o.w() / 2 / std::fabs(ux) : 1e300, uy ? o.h() / 2 / std::fabs(uy) : 1e300) + (arrow_style.empty() ? shrink * len : c.pt(2)), stop = len - (arrow_style.empty() ? shrink * len : c.pt(2));
        const auto on = [&](double t, double side) { return Pt{from.x + ux * t - uy * side, from.y + uy * t + ux * side}; };
        if (stop > leave) {
          if (arrow_style.empty()) {                        // a thick arrow
            const double w = c.pt(thick) / 2, hw = c.pt(head_width) / 2, hl = std::min(c.pt(head_length), stop - leave);
            Path p;
            for (Pt q : {on(leave, w), on(stop - hl, w), on(stop - hl, hw), on(stop, 0), on(stop - hl, -hw), on(stop - hl, -w), on(leave, -w)}) p.line(q.x, q.y);
            p.close(), c.draw(p, arrow_color, {c.pt(arrow_width), boxed ? Color{} : box_edge, {}, Cap::Butt, Join::Miter}, nullptr, Snap::Off);
          } else {
            const double scale = c.pt(style.size), hl = 0.4 * scale, hw = 0.2 * scale;
            const Pen pen{c.pt(arrow_width), arrow_color, {}, Cap::Round, Join::Round};
            Path p;
            const Pt s0 = on(leave, 0), tip = on(stop, 0), l = on(stop - hl, hw), r = on(stop - hl, -hw);
            p.move(s0.x, s0.y), p.line(tip.x, tip.y);
            if (arrow_style == "->") p.move(l.x, l.y), p.line(tip.x, tip.y), p.line(r.x, r.y);
            c.draw(p, {0, 0, 0, 0}, pen, nullptr, Snap::Off);
            if (arrow_style == "-|>") { Path t; t.move(l.x, l.y), t.line(tip.x, tip.y), t.line(r.x, r.y), t.close(), c.draw(t, arrow_color, pen, nullptr, Snap::Off); }
          }
        }
      }
    }
    if (boxed) {
      Path p = Path::rect(o.x0, o.y0, o.x1, o.y1);
      if (box_round) {
        const double r = pad;
        p = {}, p.move(o.x0 + r, o.y0), p.line(o.x1 - r, o.y0), p.quad({o.x1, o.y0}, {o.x1, o.y0 + r}), p.line(o.x1, o.y1 - r), p.quad({o.x1, o.y1}, {o.x1 - r, o.y1});
        p.line(o.x0 + r, o.y1), p.quad({o.x0, o.y1}, {o.x0, o.y1 - r}), p.line(o.x0, o.y0 + r), p.quad({o.x0, o.y0}, {o.x0 + r, o.y0}), p.close();
      }
      c.draw(p, box_face, {c.pt(width == 1.5 ? 1 : width), box_edge, {}, Cap::Butt, Join::Miter}, clip, Snap::Off);
    }
    write(c, text, s, at.x, at.y, clip);
  }
}
inline void Artist::legend_key(Canvas& c, const Box& at) {
  const double mid = (at.y0 + at.y1) / 2;
  if (kind == Line) {
    Path p;
    p.move(at.x0, mid), p.line(at.x1, mid);
    Pen pen{c.pt(width), faded(color, alpha), {}, dash.empty() ? Cap::Square : Cap::Butt, Join::Round};
    for (double d : dash) pen.dash.push_back(d * pen.width);
    if (drawn && width > 0) c.draw(p, {0, 0, 0, 0}, pen, nullptr);
    if (!marker.empty()) put_marker(c, *this, {(at.x0 + at.x1) / 2, mid}, size);
  } else if (kind == Points) {
    const Color k = !values.empty() ? color_in(map, 0.5) : colors.empty() ? Color{} : colors[0];
    bool filled;
    const Path m = marker_path(marker, c.pt(std::sqrt(sizes[0])), filled);
    c.draw(m.shifted((at.x0 + at.x1) / 2, mid - at.h() / 8), filled ? faded(k, alpha) : Color{0, 0, 0, 0}, {c.pt(width), faded(edges.empty() ? k : edges[0], alpha), {}, Cap::Butt, Join::Round}, nullptr, Snap::Off);
  } else if (!shapes.empty()) {
    const bool bar = shapes[0].fill.a > 0;
    Pen pen = shapes[0].edge.a > 0 ? Pen{c.pt(width), faded(shapes[0].edge, alpha), {}, Cap::Butt, Join::Miter} : Pen{};
    for (double d : dash) pen.dash.push_back(d * pen.width);
    if (bar || shapes[0].path.pts.size() > 2) c.draw(Path::rect(at.x0, at.y0, at.x1, at.y1), faded(shapes[0].fill, alpha), pen, nullptr);
    else { Path p; p.move(at.x0, mid), p.line(at.x1, mid), c.draw(p, {0, 0, 0, 0}, pen, nullptr); }
  }
}

// ---- Figure --------------------------------------------------------------------------------------------------------------------
class Figure final : public Object {
 public:
  int number = 0;
  double width, height, dpi;
  Color face{1, 1, 1, 1};
  std::vector<Ref<Axes>> axes;
  Axes* current = nullptr;
  std::string title, x_title, y_title;
  TextStyle title_style, x_style, y_style;
  double title_y = 0.98;
  double left = 0.125, right = 0.9, bottom = 0.11, top = 0.88, wspace = 0.2, hspace = 0.2;
  bool always_tight = false;

  Figure() {
    const Settings& s = settings();
    width = s.width, height = s.height, dpi = s.dpi;
    title_style.size = s.figure_title ? s.figure_title : s.font * 1.2, title_style.ha = "center", title_style.va = "top";
    x_style.size = y_style.size = s.font * 1.2, x_style.ha = y_style.ha = "center", x_style.va = "bottom", y_style.va = "center", y_style.rotation = 90, y_style.ha = "left";
  }
  Str py_type_name() override { return "Figure"; }
  Any py_call_method(std::string_view name, const py::Args& args) override;
  Ref<Axes> add_axes() { auto a = make<Axes>(this); a->serial = int(axes.size()), axes.push_back(a), current = a.get(); return a; }
  Ref<Axes> cell(int rows, int cols, int index, int last, const KwArg& kw) {
    if (rows < 1 || cols < 1) fail("Number of rows and columns must be positive integers");
    if (index < 1 || last > rows * cols || last < index) fail("num must be an integer with 1 <= num <= " + std::to_string(rows * cols) + ", not " + std::to_string(index));
    Call c("subplot", {}, kw);
    if (const std::string p = c.str("projection", "rectilinear"); p != "rectilinear") fail("PyToCPP's matplotlib does not support projection='" + p + "'");
    if (c.flag("polar", false)) fail("PyToCPP's matplotlib does not support polar axes");
    const Arg sx = c.take("sharex"), sy = c.take("sharey");
    KwArg rest = KwArg::make();
    for (const char* k : {"title", "xlabel", "ylabel", "xlim", "ylim", "facecolor", "aspect"}) if (c.has(k)) c.take(k), rest.set(k, kw.get(Str(k), Any()));
    c.end();
    const int r0 = (index - 1) / cols, c0 = (index - 1) % cols, r1 = (last - 1) / cols + 1, c1 = (last - 1) % cols + 1;
    for (const auto& a : axes)
      if (!a->placed && !a->twin && !a->bar_of && a->rows == rows && a->cols == cols && a->r0 == r0 && a->c0 == c0 && a->r1 == r1 && a->c1 == c1) return current = a.get(), a;
    auto a = add_axes();
    a->rows = rows, a->cols = cols, a->r0 = r0, a->c0 = c0, a->r1 = r1, a->c1 = c1;
    if (!sx.obj.is_none()) join(*cast<Ref<Axes>>(sx.obj), *a, 'x');
    if (!sy.obj.is_none()) join(*cast<Ref<Axes>>(sy.obj), *a, 'y');
    a->set_(rest);
    return a;
  }
  static void join(Axes& to, Axes& a, char which) {
    auto group = which == 'x' ? to.same_x : to.same_y;
    group.push_back(&a);
    for (Axes* o : group) (which == 'x' ? o->same_x : o->same_y) = group;
    Axis &m = a.axis_of(which), &t = to.axis_of(which);
    m.lo = t.lo, m.hi = t.hi, m.automatic = t.automatic, m.log = t.log, m.inverted = t.inverted;
  }
  Ref<Axes> subplot_(Args_ args, const KwArg& kw) {         // 2, 1, 1 or 211 or nothing
    if (args.empty()) return cell(1, 1, 1, 1, kw);
    if (args.size() == 1 && args[0].number()) {
      const int n = int(args[0].n);
      if (n < 111 || n > 999) fail("Integer subplot specification must be a three-digit number, not " + std::to_string(n));
      return cell(n / 100, n / 10 % 10, n % 10, n % 10, kw);
    }
    if (args.size() != 3) fail<TypeError>("subplot() takes 1 or 3 positional arguments but " + std::to_string(args.size()) + " were given");
    const int from = int(args[2].list() ? args[2].nums.at(0) : args[2].n), to = int(args[2].list() ? args[2].nums.at(1) : args[2].n);
    return cell(int(args[0].n), int(args[1].n), from, to, kw);
  }
  std::vector<Ref<Axes>> grid(Args_ args, const KwArg& kw, int& rows, int& cols) {
    Call c("subplots", args, kw, {"nrows", "ncols"});
    rows = int(c.num("nrows", 1)), cols = int(c.num("ncols", 1));
    if (rows < 1 || cols < 1) fail("Number of rows must be a positive integer, not " + std::to_string(std::min(rows, cols)));
    const auto how = [&](const char* k) { const Arg a = c.take(k); return a.none() ? std::string("none") : a.text() ? a.s : a.n != 0 ? std::string("all") : std::string("none"); };
    const std::string sx = how("sharex"), sy = how("sharey");
    c.take("squeeze");
    std::vector<double> hr = c.take("height_ratios").nums, wr = c.take("width_ratios").nums;
    if (const Arg g = c.take("gridspec_kw"); !g.none()) {
      Call k("gridspec_kw", {}, names_of(g));
      if (k.has("height_ratios")) hr = k.take("height_ratios").nums;
      if (k.has("width_ratios")) wr = k.take("width_ratios").nums;
      hspace = k.num("hspace", hspace), wspace = k.num("wspace", wspace), k.end();
    }
    if (c.has("subplot_kw")) fail("PyToCPP's matplotlib does not support subplot_kw");
    size(c), c.end();
    if ((!hr.empty() && int(hr.size()) != rows) || (!wr.empty() && int(wr.size()) != cols)) fail("Expected the given number of height and width ratios to match the number of rows and columns of the grid");
    std::vector<Ref<Axes>> out;
    for (int r = 0; r < rows; ++r) for (int k = 0; k < cols; ++k) {
      auto a = add_axes();
      a->rows = rows, a->cols = cols, a->r0 = r, a->r1 = r + 1, a->c0 = k, a->c1 = k + 1, a->row_ratios = hr, a->col_ratios = wr;
      const int fx = sx == "all" ? 0 : sx == "col" ? k : sx == "row" ? r * cols : -1, fy = sy == "all" ? 0 : sy == "row" ? r * cols : sy == "col" ? k : -1;
      if (fx >= 0 && fx < int(out.size())) join(*out[std::size_t(fx)], *a, 'x');
      if (fy >= 0 && fy < int(out.size())) join(*out[std::size_t(fy)], *a, 'y');
      if ((sx == "all" || sx == "col") && r + 1 < rows) a->x.no_text = true;
      if ((sy == "all" || sy == "row") && k > 0) a->y.no_text = true;
      out.push_back(a);
    }
    current = out.back().get();
    return out;
  }
  void size(Call& c) {
    if (const Arg f = c.take("figsize"); !f.none()) { if (f.nums.size() != 2) fail("figsize needs two numbers"); width = f.nums[0], height = f.nums[1]; if (!(width > 0 && height > 0)) fail("figure size must be positive finite not (" + Str(repr(width)).to_std() + ", " + Str(repr(height)).to_std() + ")"); }
    dpi = c.num("dpi", dpi);
    if (const Arg f = c.take("facecolor"); !f.none()) face = color_of(f);
    always_tight |= c.flag("tight_layout", false) | c.flag("constrained_layout", false);
    if (const Arg l = c.take("layout"); !l.none()) { if (l.s != "tight" && l.s != "constrained" && l.s != "none") fail("Invalid value for 'layout': '" + l.s + "'"); always_tight |= l.s != "none"; }
  }
  Ref<Axes> twin(Axes& of, char shared) {
    auto a = add_axes();
    a->rows = of.rows, a->cols = of.cols, a->r0 = of.r0, a->r1 = of.r1, a->c0 = of.c0, a->c1 = of.c1, a->placed = of.placed, a->place = of.place, a->twin = true;
    a->row_ratios = of.row_ratios, a->col_ratios = of.col_ratios;
    join(of, *a, shared);
    if (shared == 'y') fail("PyToCPP's matplotlib does not support twiny()");
    a->x.shown = false, a->y.far = true;
    return a;
  }
  Ref<Axes> colorbar_(Args_ args, const KwArg& kw) {
    Call c("colorbar", args, kw, {"mappable", "cax", "ax"});
    const Arg m = c.take("mappable"), on = c.take("ax");
    if (c.has("cax")) fail("PyToCPP's matplotlib does not support cax in colorbar()");
    ArtistRef of;
    if (m.none()) { if (current) for (const auto& a : current->artists) if (a->kind == Artist::Picture_ || !a->values.empty()) of = a; }
    else of = cast<ArtistRef>(m.obj);
    if (!of || (of->kind != Artist::Picture_ && of->values.empty())) fail<RuntimeError>("No mappable was found to use for colorbar creation. First define a mappable such as an image (with imshow) or a contour set (with contourf).");
    if (on.list()) fail("PyToCPP's matplotlib supports only one axes as ax in colorbar()");
    Axes* parent = !on.obj.is_none() ? cast<Ref<Axes>>(on.obj).get() : of->axes;
    Axes* before = current;
    auto a = add_axes();
    a->bar_of = parent, a->bar_for = of, a->bar_flat = c.str("orientation", "vertical") == "horizontal";
    a->bar_part = c.num("fraction", 0.15), a->bar_pad = c.num("pad", a->bar_flat ? 0.15 : 0.05), a->bar_shrink = c.num("shrink", 1), a->bar_aspect = c.num("aspect", 20);
    Axis &v = a->bar_flat ? a->x : a->y, &other = a->bar_flat ? a->y : a->x;
    other.shown = false, v.far = !a->bar_flat, v.lo = of->low, v.hi = of->high, v.automatic = other.automatic = false, v.log = of->log_norm;
    if (v.lo == v.hi) v.hi = v.lo + 1;
    if (c.has("label")) a->label_(a->bar_flat ? 'x' : 'y', {c.take("label")}, KwArg::make());
    if (c.has("ticks")) v.fixed = true, v.at = c.take("ticks").nums;
    c.end(), parent->bars.push_back(a.get()), current = before;
    return a;
  }
  void draw(Canvas& c) {
    for (const auto& a : axes) a->update();
    c.draw(Path::rect(0, 0, c.width, c.height), face, {}, nullptr);
    for (const auto& a : axes) a->draw(c);
    if (!title.empty()) write(c, title, title_style, 0.5 * c.width, title_y * c.height);
    if (!x_title.empty()) write(c, x_title, x_style, 0.5 * c.width, 0.01 * c.height);
    if (!y_title.empty()) write(c, y_title, y_style, 0.02 * c.width, 0.5 * c.height);
  }
  void tight(double pad = 1.08, double h_pad = -1, double w_pad = -1) {   // as matplotlib's _tight_layout.py
    for (const auto& a : axes) a->update();
    Canvas&& c = Measure(width * dpi, height * dpi, dpi);
    int rows = 1, cols = 1;
    for (const auto& a : axes) if (!a->placed && !a->bar_of) rows = std::max(rows, a->rows), cols = std::max(cols, a->cols);
    std::vector<double> xs(std::size_t(cols + 1)), ys(std::size_t(rows + 1));
    const double in = pad * settings().font / 72, across = (w_pad < 0 ? pad : w_pad) * settings().font / 72, down = (h_pad < 0 ? pad : h_pad) * settings().font / 72;
    std::map<Axes*, Box> outer;
    for (const auto& a : axes) {
      if (!a->visible || a->placed) continue;
      Measure m(width * dpi, height * dpi, dpi);
      a->draw(m), m.box.add(a->box_);
      if (!m.box.empty()) outer[a->bar_of ? a->bar_of : a.get()].add(m.box);
    }
    for (const auto& [a, b] : outer) {
      Box p = a->cell_box();
      if (a->equal && a->bars.empty()) p = {a->box_.x0 / c.width, a->box_.y0 / c.height, a->box_.x1 / c.width, a->box_.y1 / c.height};
      const auto up = [](double& v, double n) { v = std::max(v, n); };
      const int row = rows / a->rows, col = cols / a->cols;
      up(xs[std::size_t(a->c0 * col)], p.x0 - b.x0 / c.width), up(xs[std::size_t(a->c1 * col)], b.x1 / c.width - p.x1);
      up(ys[std::size_t(a->r0 * row)], b.y1 / c.height - p.y1), up(ys[std::size_t(a->r1 * row)], p.y0 - b.y0 / c.height);
      if (a->c0 > 0) gaps_[{a->r0 * row, a->c0 * col, 0}] += p.x0 - b.x0 / c.width;
      if (a->c1 < a->cols) gaps_[{a->r0 * row, a->c1 * col, 0}] += b.x1 / c.width - p.x1;
      if (a->r0 > 0) gaps_[{a->r0 * row, a->c0 * col, 1}] += b.y1 / c.height - p.y1;
      if (a->r1 < a->rows) gaps_[{a->r1 * row, a->c0 * col, 1}] += p.y0 - b.y0 / c.height;
    }
    double gx = 0, gy = 0;
    for (const auto& [k, v] : gaps_) (std::get<2>(k) ? gy : gx) = std::max(std::get<2>(k) ? gy : gx, v);
    gaps_.clear();
    double ml = xs.front() + in / width, mr = xs.back() + in / width, mt = ys.front() + in / height, mb = ys.back() + in / height;
    if (!title.empty()) { Measure m(width * dpi, height * dpi, dpi); mt += lay_out(m, title, title_style, 0, 0).box.h() / c.height + in / height; }
    if (!x_title.empty()) { Measure m(width * dpi, height * dpi, dpi); mb += lay_out(m, x_title, x_style, 0, 0).box.h() / c.height + in / height; }
    if (!y_title.empty()) { Measure m(width * dpi, height * dpi, dpi); ml += lay_out(m, y_title, y_style, 0, 0).box.w() / c.width + in / width; }
    if (ml + mr >= 1 || mt + mb >= 1) return;               // "Tight layout not applied"
    left = ml, right = 1 - mr, bottom = mb, top = 1 - mt;
    if (cols > 1) { const double g = gx + across / width, w = (1 - ml - mr - g * (cols - 1)) / cols; if (w > 0) wspace = g / w; }
    if (rows > 1) { const double g = gy + down / height, h = (1 - mt - mb - g * (rows - 1)) / rows; if (h > 0) hspace = g / h; }
  }
  void save_(const std::string& path, Call& c) {
    std::string kind;
    if (const auto dot = path.rfind('.'); dot != std::string::npos && path.find('/', dot) == std::string::npos) kind = path.substr(dot + 1);
    std::string name = path;
    if (kind.empty() && !c.has("format")) name += ".png", kind = "png";
    kind = c.str("format", kind);
    std::transform(kind.begin(), kind.end(), kind.begin(), [](unsigned char x) { return char(std::tolower(x)); });
    const Arg res = c.take("dpi");
    const double use = res.number() ? res.n : settings().save_dpi ? settings().save_dpi : dpi, pad = c.num("pad_inches", 0.1);
    const std::string box = c.str("bbox_inches", "");
    if (!box.empty() && box != "tight") fail("PyToCPP's matplotlib supports only bbox_inches='tight'");
    const Color was = face;
    if (const Arg f = c.take("facecolor"); !f.none() && f.s != "auto") face = color_of(f);
    const bool clear = c.flag("transparent", false);
    c.take("edgecolor"), c.end();
    if (kind != "png" && kind != "svg") { face = was; fail("Format '" + kind + "' is not supported by PyToCPP's matplotlib (supported formats: png, svg)"); }
    std::vector<Color> faces;
    if (clear) { face.a = 0; for (const auto& a : axes) faces.push_back(a->face), a->face.a = 0; }
    if (always_tight) tight();
    const double unit = kind == "svg" ? 72 : use;
    Box cut{0, 0, width * unit, height * unit};
    if (box == "tight") {
      Measure m(width * unit, height * unit, unit);
      const Color paper = face;
      face.a = 0, draw(m), face = paper;
      if (!m.box.empty()) cut = {m.box.x0 - pad * unit, m.box.y0 - pad * unit, m.box.x1 + pad * unit, m.box.y1 + pad * unit};
    }
    std::string out;
    if (kind == "svg") {
      Svg s(width * unit, height * unit, unit);
      draw(s), out = s.text();
      if (box == "tight") {
        const std::string all = "width=\"" + Svg::n(s.width) + "pt\" height=\"" + Svg::n(s.height) + "pt\" viewBox=\"0 0 " + Svg::n(s.width) + " " + Svg::n(s.height) + "\"";
        const std::string rect = "<rect x=\"" + Svg::n(cut.x0) + "\" y=\"" + Svg::n(s.height - cut.y1) + "\" width=\"" + Svg::n(cut.w()) + "\" height=\"" + Svg::n(cut.h()) + "\" fill=\"" + Svg::hex(face) + "\"/>\n";
        out.replace(out.find(all), all.size() + 2, "width=\"" + Svg::n(cut.w()) + "pt\" height=\"" + Svg::n(cut.h()) + "pt\" viewBox=\"" + Svg::n(cut.x0) + " " + Svg::n(s.height - cut.y1) + " " + Svg::n(cut.w()) + " " + Svg::n(cut.h()) + "\">\n" + (face.a > 0 ? rect : ""));
      }
    } else if (box == "tight") out = png(render(use, cut), use);
    else out = png(render(use, cut), use);
    face = was;
    if (clear) for (std::size_t i = 0; i < axes.size(); ++i) axes[i]->face = faces[i];
    std::FILE* f = std::fopen(name.c_str(), "wb");
    if (!f) throw_os_error(Str(name));
    const bool ok = std::fwrite(out.data(), 1, out.size(), f) == out.size();
    if (std::fclose(f) != 0 || !ok) throw_os_error(Str(name));
  }
  Picture render(double use, const Box& cut) {
    Pixels p(width * use + 1e-6, height * use + 1e-6, use);
    draw(p);
    const Picture all = p.picture();
    const int x0 = int(std::floor(cut.x0 + 1e-6)), y0 = int(std::floor(p.h - cut.y1 + 1e-6)), w = int(std::ceil(cut.x1 - 1e-6)) - x0, h = int(std::ceil(p.h - cut.y0 - 1e-6)) - y0;
    if (x0 == 0 && y0 == 0 && w == p.w && h == p.h) return all;
    if (x0 >= 0 && y0 >= 0 && x0 + w <= p.w && y0 + h <= p.h) {
      Picture out{w, h, std::vector<std::uint8_t>(std::size_t(w) * h * 4)};
      for (int y = 0; y < h; ++y) std::memcpy(&out.rgba[std::size_t(y) * w * 4], &all.rgba[(std::size_t(y + y0) * all.w + x0) * 4], std::size_t(w) * 4);
      return out;
    }
    // Something reaches out of the figure (a legend beside it): draw everything on a larger sheet.
    Moved m(std::max(1, w), std::max(1, h), use, width * use, height * use, -double(x0), double(h + y0 - p.h));
    m.sheet.draw(Path::rect(0, 0, m.sheet.width, m.sheet.height), face, {}, nullptr);
    draw(m);
    return m.sheet.picture();
  }
  class Moved final : public Canvas {
   public:
    Pixels sheet;
    double dx, dy;
    Moved(double w, double h, double dpi, double fw, double fh, double dx, double dy) : Canvas(fw, fh, dpi), sheet(w, h, dpi), dx(dx), dy(dy) {}
    const Box* move(const Box* b) { return b ? (box_ = {b->x0 + dx, b->y0 + dy, b->x1 + dx, b->y1 + dy}, &box_) : nullptr; }
    void draw(const Path& p, const Color& fill, const Pen& pen, const Box* clip, Snap snap = Snap::Auto) override { sheet.draw(p.shifted(dx, dy), fill, pen, move(clip), snap); }
    void image(const Picture& p, const Box& at, const Box* clip, bool smooth) override { sheet.image(p, {at.x0 + dx, at.y0 + dy, at.x1 + dx, at.y1 + dy}, move(clip), smooth); }

   private:
    Box box_;
  };

 private:
  std::map<std::tuple<int, int, int>, double> gaps_;
};
inline Box Axes::cell_box() const {
  if (placed) return place;
  const auto edges = [](double from, double to, int n, double space, const std::vector<double>& ratios, int a, int b) {
    const double one = (to - from) / (n + space * (n - 1)), gap = space * one, all = one * n;
    double sum = 0, lo = 0, hi = 0;
    for (int i = 0; i < n; ++i) sum += ratios.empty() ? 1 : ratios[std::size_t(i)];
    for (int i = 0; i < b; ++i) { const double w = all * (ratios.empty() ? 1 : ratios[std::size_t(i)]) / sum; if (i < a) lo += w; hi += w; }
    return std::pair{from + lo + gap * a, from + hi + gap * (b - 1)};
  };
  const auto [x0, x1] = edges(figure->left, figure->right, cols, figure->wspace, col_ratios, c0, c1);
  const auto [y0, y1] = edges(0, figure->top - figure->bottom, rows, figure->hspace, row_ratios, r0, r1);
  return {x0, figure->top - y1, x1, figure->top - y0};
}
}  // namespace py::mpl
