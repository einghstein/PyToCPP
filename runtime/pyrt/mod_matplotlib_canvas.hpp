// matplotlib, part 1: paths, letters, and the canvases that draw them (pixels, SVG, measuring).
// Coordinates are pixels with y going up, as in matplotlib.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "mod_matplotlib_data.hpp"

namespace py::mpl {

struct Color {
  double r = 0, g = 0, b = 0, a = 1;
  static Color hex(unsigned v) { return {(v >> 16 & 255) / 255.0, (v >> 8 & 255) / 255.0, (v & 255) / 255.0, 1}; }
};
struct Pt { double x = 0, y = 0; };
struct Box {
  double x0 = 1e300, y0 = 1e300, x1 = -1e300, y1 = -1e300;
  bool empty() const { return x1 < x0; }
  double w() const { return x1 - x0; }
  double h() const { return y1 - y0; }
  void add(double x, double y) { x0 = std::min(x0, x), x1 = std::max(x1, x), y0 = std::min(y0, y), y1 = std::max(y1, y); }
  void add(const Box& b) { if (!b.empty()) add(b.x0, b.y0), add(b.x1, b.y1); }
};

// ---- Paths ---------------------------------------------------------------------------------------
struct Path {
  enum Op : char { Move, Line, Quad, Cubic, Close };
  std::vector<Op> ops;
  std::vector<Pt> pts;
  void move(double x, double y) { ops.push_back(Move), pts.push_back({x, y}); }
  void line(double x, double y) { ops.push_back(ops.empty() ? Move : Line), pts.push_back({x, y}); }
  void quad(Pt c, Pt e) { ops.push_back(Quad), pts.push_back(c), pts.push_back(e); }
  void cubic(Pt a, Pt b, Pt e) { ops.push_back(Cubic), pts.push_back(a), pts.push_back(b), pts.push_back(e); }
  void close() { ops.push_back(Close); }
  void add(const Path& o) { ops.insert(ops.end(), o.ops.begin(), o.ops.end()), pts.insert(pts.end(), o.pts.begin(), o.pts.end()); }
  static Path rect(double x0, double y0, double x1, double y1) {
    Path p;
    p.move(x0, y0), p.line(x1, y0), p.line(x1, y1), p.line(x0, y1), p.close();
    return p;
  }
  static Path arc(Pt c, double rx, double ry, double from, double to, bool join = false) {   // radians
    Path p;
    const int n = std::max(1, static_cast<int>(std::ceil(std::fabs(to - from) / (M_PI / 4) - 1e-9)));
    const double d = (to - from) / n, k = 4.0 / 3.0 * std::tan(d / 4);
    const auto at = [&](double x, double y) { return Pt{c.x + rx * x, c.y + ry * y}; };
    const Pt s = at(std::cos(from), std::sin(from));
    join ? p.line(s.x, s.y) : p.move(s.x, s.y);
    if (join) p.ops[0] = Line;
    for (int i = 0; i < n; ++i) {
      const double a = from + d * i, b = a + d;
      p.cubic(at(std::cos(a) - k * std::sin(a), std::sin(a) + k * std::cos(a)), at(std::cos(b) + k * std::sin(b), std::sin(b) - k * std::cos(b)),
              at(std::cos(b), std::sin(b)));
    }
    return p;
  }
  static Path circle(Pt c, double r) {
    Path p = arc(c, r, r, 0, 2 * M_PI);
    p.close();
    return p;
  }
  template <class F>
  Path map(F f) const {
    Path p = *this;
    for (Pt& q : p.pts) q = f(q);
    return p;
  }
  Path shifted(double x, double y) const { return map([=](Pt p) { return Pt{p.x + x, p.y + y}; }); }
  Box bounds() const {
    Box b;
    for (Pt p : pts) if (std::isfinite(p.x) && std::isfinite(p.y)) b.add(p.x, p.y);
    return b;
  }
};
struct Poly { std::vector<Pt> p; bool closed = false; };
inline std::vector<Poly> flatten(const Path& path) {
  std::vector<Poly> out;
  std::size_t i = 0;
  Pt at;
  const auto to = [&](Pt p) { if (out.empty() || out.back().closed) out.push_back({{at}, false}); out.back().p.push_back(at = p); };
  const auto steps = [](double length) { return std::clamp(static_cast<int>(std::sqrt(length) * 1.6) + 2, 3, 64); };
  for (Path::Op op : path.ops) switch (op) {
    case Path::Move: at = path.pts[i++], out.push_back({{at}, false}); break;
    case Path::Line: to(path.pts[i++]); break;
    case Path::Quad: {
      const Pt a = at, c = path.pts[i], e = path.pts[i + 1];
      i += 2;
      const int n = steps(std::hypot(c.x - a.x, c.y - a.y) + std::hypot(e.x - c.x, e.y - c.y));
      for (int k = 1; k <= n; ++k) {
        const double t = double(k) / n, u = 1 - t;
        to({u * u * a.x + 2 * u * t * c.x + t * t * e.x, u * u * a.y + 2 * u * t * c.y + t * t * e.y});
      }
      break;
    }
    case Path::Cubic: {
      const Pt a = at, b = path.pts[i], c = path.pts[i + 1], e = path.pts[i + 2];
      i += 3;
      const int n = steps(std::hypot(b.x - a.x, b.y - a.y) + std::hypot(c.x - b.x, c.y - b.y) + std::hypot(e.x - c.x, e.y - c.y));
      for (int k = 1; k <= n; ++k) {
        const double t = double(k) / n, u = 1 - t;
        to({u * u * u * a.x + 3 * u * u * t * b.x + 3 * u * t * t * c.x + t * t * t * e.x, u * u * u * a.y + 3 * u * u * t * b.y + 3 * u * t * t * c.y + t * t * t * e.y});
      }
      break;
    }
    case Path::Close: if (!out.empty()) out.back().closed = true, at = out.back().p[0]; break;
  }
  return out;
}

enum class Cap : char { Butt, Round, Square };
enum class Join : char { Miter, Round, Bevel };
struct Pen {
  double width = 0;                                         // pixels; 0: no line
  Color color;
  std::vector<double> dash;                                 // pixels
  Cap cap = Cap::Butt;
  Join join = Join::Miter;
};

// The outline of a line of some width.
inline void outline(const Poly& in, double width, Cap cap, Join join, std::vector<Poly>& out) {
  std::vector<Pt> p;
  for (Pt q : in.p) if (p.empty() || std::hypot(q.x - p.back().x, q.y - p.back().y) > 1e-6) p.push_back(q);
  const bool closed = in.closed;
  if (closed && p.size() > 1 && std::hypot(p[0].x - p.back().x, p[0].y - p.back().y) <= 1e-6) p.pop_back();
  const double w = width / 2;
  const int n = static_cast<int>(p.size());
  if (n == 0) return;
  const auto arc = [&](std::vector<Pt>& o, Pt c, double from, double to) {
    const int k = std::max(1, static_cast<int>(std::fabs(to - from) / (2 * std::acos(std::max(0.0, 1 - 0.1 / std::max(w, 0.11))))) + 1);
    for (int i = 0; i <= k; ++i) o.push_back({c.x + w * std::cos(from + (to - from) * i / k), c.y + w * std::sin(from + (to - from) * i / k)});
  };
  if (n == 1) {
    if (cap == Cap::Round) { Poly dot{{}, true}; arc(dot.p, p[0], 0, 2 * M_PI), out.push_back(dot); }
    if (cap == Cap::Square) out.push_back({{{p[0].x - w, p[0].y - w}, {p[0].x + w, p[0].y - w}, {p[0].x + w, p[0].y + w}, {p[0].x - w, p[0].y + w}}, true});
    return;
  }
  const auto corner = [&](std::vector<Pt>& o, Pt a, Pt b, Pt c) {   // the right side of a, b, c
    const double l1 = std::hypot(b.x - a.x, b.y - a.y), l2 = std::hypot(c.x - b.x, c.y - b.y);
    const Pt n1{(b.y - a.y) / l1 * w, -(b.x - a.x) / l1 * w}, n2{(c.y - b.y) / l2 * w, -(c.x - b.x) / l2 * w};
    const double cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x), dot = (n1.x * n2.x + n1.y * n2.y) / (w * w);
    const Pt sum{n1.x + n2.x, n1.y + n2.y};
    const double k = 2 / (sum.x * sum.x + sum.y * sum.y + 1e-300) * w * w;
    const Pt miter{b.x + sum.x * k, b.y + sum.y * k};
    if (cross < 0 && dot < 0.99999) {                       // the inner side
      if (std::hypot(miter.x - b.x, miter.y - b.y) <= std::min(l1, l2)) o.push_back(miter);
      else o.push_back({b.x + n1.x, b.y + n1.y}), o.push_back(b), o.push_back({b.x + n2.x, b.y + n2.y});
    } else if (dot > 0.99) o.push_back({b.x + n1.x, b.y + n1.y}), o.push_back({b.x + n2.x, b.y + n2.y});
    else if (join == Join::Round) {
      const double from = std::atan2(n1.y, n1.x);
      double to = std::atan2(n2.y, n2.x);
      if (to < from) to += 2 * M_PI;
      arc(o, b, from, to);
    } else if (join == Join::Miter && std::sqrt(std::max(0.0, 2 / (1 + dot + 1e-300))) <= 4) o.push_back(miter);
    else o.push_back({b.x + n1.x, b.y + n1.y}), o.push_back({b.x + n2.x, b.y + n2.y});
  };
  if (closed && n > 2) {
    Poly one{{}, true}, two{{}, true};
    for (int i = 0; i < n; ++i) corner(one.p, p[(i + n - 1) % n], p[i], p[(i + 1) % n]);
    for (int i = n - 1; i >= 0; --i) corner(two.p, p[(i + 1) % n], p[i], p[(i + n - 1) % n]);
    out.push_back(one), out.push_back(two);
    return;
  }
  Poly all{{}, true};
  const auto end = [&](Pt a, Pt b) {                        // around b, coming from a
    const double l = std::hypot(b.x - a.x, b.y - a.y);
    const Pt d{(b.x - a.x) / l * w, (b.y - a.y) / l * w}, r{d.y, -d.x};
    if (cap == Cap::Round) { const double from = std::atan2(r.y, r.x); return arc(all.p, b, from, from + M_PI); }
    const double e = cap == Cap::Square ? 1 : 0;
    all.p.push_back({b.x + r.x + d.x * e, b.y + r.y + d.y * e}), all.p.push_back({b.x - r.x + d.x * e, b.y - r.y + d.y * e});
  };
  for (int i = 1; i + 1 < n; ++i) corner(all.p, p[i - 1], p[i], p[i + 1]);
  end(p[n - 2], p[n - 1]);
  for (int i = n - 2; i > 0; --i) corner(all.p, p[i + 1], p[i], p[i - 1]);
  end(p[1], p[0]);
  out.push_back(all);
}
inline std::vector<Poly> dashed(const std::vector<Poly>& in, const std::vector<double>& dash) {
  std::vector<Poly> out;
  double total = 0;
  for (double d : dash) total += d;
  if (!(total > 1e-6)) return in;
  for (Poly line : in) {
    if (line.closed) line.p.push_back(line.p[0]);
    std::size_t k = 0;
    double left = dash[0];
    bool on = true;
    Poly now{{line.p[0]}, false};
    for (std::size_t i = 1; i < line.p.size(); ++i) {
      Pt a = line.p[i - 1];
      const Pt b = line.p[i];
      double len = std::hypot(b.x - a.x, b.y - a.y);
      while (len > left) {
        const double t = left / len;
        a = {a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t}, len -= left;
        if (on) now.p.push_back(a), out.push_back(now);
        now = {{a}, false}, on = !on, k = (k + 1) % dash.size(), left = std::max(dash[k], 1e-9);
      }
      left -= len;
      if (on) now.p.push_back(b);
    }
    if (on && now.p.size() > 1) out.push_back(now);
  }
  return out;
}

// ---- Canvases ----------------------------------------------------------------------------------------
struct Picture {                                            // rows from the top, RGBA
  int w = 0, h = 0;
  std::vector<std::uint8_t> rgba;
};
enum class Snap : char { Auto, Off };
class Canvas {
 public:
  double width, height, dpi;
  Canvas(double w, double h, double dpi) : width(w), height(h), dpi(dpi) {}
  virtual ~Canvas() = default;
  double pt(double points) const { return points * dpi / 72; }
  // fill.a == 0: not filled.  `clip` in pixels.
  virtual void draw(const Path& path, const Color& fill, const Pen& pen, const Box* clip, Snap snap = Snap::Auto) = 0;
  virtual void image(const Picture& picture, const Box& at, const Box* clip, bool smooth) = 0;
};
class Measure final : public Canvas {
 public:
  Box box;
  using Canvas::Canvas;
  void take(Box b, double grow, const Box* clip) {
    if (b.empty()) return;
    b.x0 -= grow, b.y0 -= grow, b.x1 += grow, b.y1 += grow;
    if (clip) b.x0 = std::max(b.x0, clip->x0), b.y0 = std::max(b.y0, clip->y0), b.x1 = std::min(b.x1, clip->x1), b.y1 = std::min(b.y1, clip->y1);
    if (b.y1 >= b.y0) box.add(b);
  }
  void draw(const Path& path, const Color& fill, const Pen& pen, const Box* clip, Snap = Snap::Auto) override {
    if (fill.a > 0 || pen.width > 0) take(path.bounds(), pen.width / 2, clip);
  }
  void image(const Picture&, const Box& at, const Box* clip, bool) override { take(at, 0, clip); }
};

inline bool straight(const Path& p) {                       // only horizontal and vertical lines
  if (p.pts.size() > 1024 || p.pts.size() < 2) return false;
  std::size_t i = 0;
  Pt at, start;
  const auto level = [](Pt a, Pt b) { return std::fabs(a.x - b.x) < 1e-4 || std::fabs(a.y - b.y) < 1e-4; };
  for (Path::Op op : p.ops) {
    if (op == Path::Quad || op == Path::Cubic) return false;
    if (op == Path::Close) { if (!level(at, start)) return false; continue; }
    const Pt q = p.pts[i++];
    if (op == Path::Line && !level(at, q)) return false;
    if (op == Path::Move) start = q;
    at = q;
  }
  return true;
}

class Pixels final : public Canvas {
 public:
  int w, h;
  std::vector<float> data;                                  // RGBA, multiplied by alpha, rows from the top
  Pixels(double pw, double ph, double dpi) : Canvas(pw, ph, dpi), w(static_cast<int>(pw)), h(static_cast<int>(ph)) {
    if (w < 1 || h < 1 || w > 65535 || h > 65535) throw_error<ValueError>("Image size of " + std::to_string(w) + "x" + std::to_string(h) + " pixels is too large or too small. It must be less than 2^16 in each direction.");
    data.assign(static_cast<std::size_t>(w) * h * 4, 0.f);
  }
  void draw(const Path& given, const Color& fill, const Pen& pen, const Box* clip, Snap snap = Snap::Auto) override {
    const double shift = std::lround(pen.width) % 2 ? 0.5 : 0.0;
    const bool snaps = snap == Snap::Auto && straight(given);
    const Path path = given.map([&](Pt p) {
      p.y = h - p.y;
      if (snaps) p.x = std::floor(p.x + 0.5) + shift, p.y = std::floor(p.y + 0.5) + shift;
      return Pt{std::clamp(p.x, -1e6, 1e6), std::clamp(p.y, -1e6, 1e6)};
    });
    std::vector<Poly> lines = flatten(path);
    if (fill.a > 0) shade(lines, fill, clip);
    if (pen.width > 0 && pen.color.a > 0) {
      if (!pen.dash.empty()) lines = dashed(lines, pen.dash);
      std::vector<Poly> outlines;
      for (const Poly& l : lines) outline(l, pen.width, pen.cap, pen.join, outlines);
      shade(outlines, pen.color, clip);
    }
  }
  void image(const Picture& s, const Box& at, const Box* clip, bool smooth) override {
    const double x0 = at.x0, y0 = h - at.y1, sx = s.w / at.w(), sy = s.h / at.h();
    const auto [l, t, r, b] = limits(clip);
    const int from_x = std::max(l, static_cast<int>(std::lround(x0))), to_x = std::min(r, static_cast<int>(std::lround(at.x1)));
    const int from_y = std::max(t, static_cast<int>(std::lround(y0))), to_y = std::min(b, static_cast<int>(std::lround(h - at.y0)));
    for (int y = from_y; y < to_y; ++y)
      for (int x = from_x; x < to_x; ++x) {
        const double u = (x + 0.5 - x0) * sx, v = (y + 0.5 - y0) * sy;
        float c[4] = {};
        if (smooth && (sx > 1 || sy > 1)) {                 // smaller than the data: the mean of what falls in
          const int u0 = std::clamp(int(u - sx / 2), 0, s.w - 1), u1 = std::clamp(int(std::ceil(u + sx / 2)), u0 + 1, s.w);
          const int v0 = std::clamp(int(v - sy / 2), 0, s.h - 1), v1 = std::clamp(int(std::ceil(v + sy / 2)), v0 + 1, s.h);
          for (int j = v0; j < v1; ++j)
            for (int i = u0; i < u1; ++i) for (int k = 0; k < 4; ++k) c[k] += s.rgba[(std::size_t(j) * s.w + i) * 4 + k];
          for (float& k : c) k /= float((u1 - u0) * (v1 - v0) * 255);
        } else {
          const std::uint8_t* q = &s.rgba[(std::size_t(std::clamp(int(std::floor(v)), 0, s.h - 1)) * s.w + std::clamp(int(std::floor(u)), 0, s.w - 1)) * 4];
          for (int k = 0; k < 4; ++k) c[k] = q[k] / 255.f;
        }
        blend(&data[(std::size_t(y) * w + x) * 4], {c[0], c[1], c[2], c[3]}, 1);
      }
  }
  Picture picture() const {
    Picture p{w, h, std::vector<std::uint8_t>(data.size())};
    for (std::size_t i = 0; i < data.size(); i += 4) {
      const float a = data[i + 3];
      for (int k = 0; k < 3; ++k) p.rgba[i + k] = static_cast<std::uint8_t>(std::clamp(a > 0 ? data[i + k] / a : 1.f, 0.f, 1.f) * 255 + 0.5f);
      p.rgba[i + 3] = static_cast<std::uint8_t>(std::clamp(a, 0.f, 1.f) * 255 + 0.5f);
    }
    return p;
  }

 private:
  std::vector<float> cover_;
  std::array<int, 4> limits(const Box* c) const {
    if (!c) return {0, 0, w, h};
    const auto r = [](double v) { return static_cast<int>(std::floor(v + 0.5)); };
    return {std::max(0, r(c->x0)), std::max(0, r(h - c->y1)), std::min(w, r(c->x1)), std::min(h, r(h - c->y0))};
  }
  static void blend(float* to, const Color& c, float cover) {
    const float a = static_cast<float>(c.a) * cover, keep = 1 - a;
    to[0] = float(c.r) * a + to[0] * keep, to[1] = float(c.g) * a + to[1] * keep, to[2] = float(c.b) * a + to[2] * keep, to[3] = a + to[3] * keep;
  }
  // Exact coverage of every pixel: each edge adds its signed area, a sum along the row gives the rest.
  void shade(const std::vector<Poly>& polys, const Color& c, const Box* clip) {
    Box b;
    for (const Poly& p : polys) if (p.p.size() > 2) for (Pt q : p.p) b.add(q.x, q.y);
    if (b.empty()) return;
    const auto [l, t, r, u] = limits(clip);
    const int x0 = std::max(l, int(std::floor(b.x0))), y0 = std::max(t, int(std::floor(b.y0)));
    const int x1 = std::min(r, int(std::ceil(b.x1)) + 1), y1 = std::min(u, int(std::ceil(b.y1)) + 1);
    if (x1 <= x0 || y1 <= y0) return;
    const int cw = x1 - x0, ch = y1 - y0;
    cover_.assign(std::size_t(cw + 2) * ch, 0.f);
    for (const Poly& p : polys) {
      if (p.p.size() < 3) continue;
      for (std::size_t i = 0; i < p.p.size(); ++i) edge(p.p[i], p.p[(i + 1) % p.p.size()], x0, y0, cw, ch);
    }
    for (int y = 0; y < ch; ++y) {
      float sum = 0;
      const float* row = &cover_[std::size_t(cw + 2) * y];
      float* to = &data[(std::size_t(y + y0) * w + x0) * 4];
      for (int x = 0; x < cw; ++x, to += 4) {
        sum += row[x];
        const float k = std::min(std::fabs(sum), 1.f);
        if (k > 0.002f) blend(to, c, k);
      }
    }
  }
  void edge(Pt a, Pt b, int x0, int y0, int cw, int ch) {
    a.x -= x0, b.x -= x0, a.y -= y0, b.y -= y0;
    if (a.y == b.y) return;
    float dir = 1;
    if (a.y > b.y) std::swap(a, b), dir = -1;
    if (b.y <= 0 || a.y >= ch) return;
    const double slope = (b.x - a.x) / (b.y - a.y);
    double x = a.x;
    if (a.y < 0) x -= a.y * slope;
    const double top = std::max(a.y, 0.0);
    for (int y = int(top); y < std::min(ch, int(std::ceil(b.y))); ++y) {
      const double from = std::max<double>(y, a.y), to = std::min<double>(y + 1, b.y), dy = to - from, next = x + slope * dy;
      float* row = &cover_[std::size_t(cw + 2) * y];
      double u = std::clamp(std::min(x, next), 0.0, double(cw)), v = std::clamp(std::max(x, next), 0.0, double(cw));
      const float d = static_cast<float>(dir * dy);
      const int ui = int(u), vi = int(std::ceil(v));
      if (vi <= ui + 1) {
        const float mid = static_cast<float>((u + v) / 2 - ui);
        row[ui] += d * (1 - mid), row[ui + 1] += d * mid;
      } else {
        const double s = 1 / (v - u), first = 1 - (u - ui), am = 0.5 * s * first * first, last = v - vi + 1, en = 0.5 * s * last * last;
        row[ui] += float(d * am);
        if (vi == ui + 2) row[ui + 1] += float(d * (1 - am - en));
        else {
          const double a1 = s * (first + 0.5);
          row[ui + 1] += float(d * (a1 - am));
          for (int i = ui + 2; i < vi - 1; ++i) row[i] += float(d * s);
          row[vi - 1] += float(d * (1 - (a1 + (vi - ui - 3) * s) - en));
        }
        row[vi] += float(d * en);
      }
      x = next;
    }
  }
};

// ---- PNG ---------------------------------------------------------------------------------------------------
inline std::uint32_t crc(const std::string& s) {
  std::uint32_t c = ~0u;
  for (unsigned char b : s) {
    c ^= b;
    for (int k = 0; k < 8; ++k) c = c >> 1 ^ (c & 1 ? 0xEDB88320u : 0);
  }
  return ~c;
}
inline std::string packed(const std::string& in) {          // zlib format: matches, with the fixed codes
  std::string out = "\x78\x9c";
  std::uint64_t bits = 0;
  int have = 0;
  const auto put = [&](std::uint32_t v, int n) {
    for (bits |= std::uint64_t(v) << have, have += n; have >= 8; have -= 8, bits >>= 8) out += static_cast<char>(bits & 255);
  };
  const auto code = [&](std::uint32_t v, int n) { std::uint32_t r = 0; for (int i = 0; i < n; ++i) r |= (v >> i & 1) << (n - 1 - i); put(r, n); };
  const auto symbol = [&](int s) { s < 144 ? code(48 + s, 8) : s < 256 ? code(400 + s - 144, 9) : s < 280 ? code(s - 256, 7) : code(192 + s - 280, 8); };
  static constexpr int kLen[] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
  static constexpr int kLenBits[] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
  put(1, 1), put(1, 2);
  const int n = static_cast<int>(in.size());
  std::vector<int> head(1 << 15, -1), prev(in.size(), -1);
  const auto key = [&](int i) { return ((std::uint8_t(in[i]) << 16 | std::uint8_t(in[i + 1]) << 8 | std::uint8_t(in[i + 2])) * 2654435761u) >> 17; };
  for (int i = 0; i < n;) {
    int best = 0, from = 0;
    if (i + 3 < n) {
      int tries = 24;
      for (int j = head[key(i)]; j >= 0 && i - j <= 32768 && tries--; j = prev[j]) {
        int k = 0;
        while (k < 258 && i + k < n && in[j + k] == in[i + k]) ++k;
        if (k > best) best = k, from = i - j;
        if (k == 258) break;
      }
    }
    if (best < 3) best = 1, symbol(std::uint8_t(in[i]));
    else {
      int l = 28;
      while (kLen[l] > best) --l;
      symbol(257 + l), put(best - kLen[l], kLenBits[l]);
      int d = 0, base = 1, extra = 0;
      while (true) {
        extra = d < 4 ? 0 : d / 2 - 1;
        if (from < base + (1 << extra)) break;
        base += 1 << extra, ++d;
      }
      code(d, 5), put(from - base, extra);
    }
    for (int e = i + best; i < e; ++i) if (i + 3 < n) { const auto h = key(i); prev[i] = head[h], head[h] = i; }
  }
  symbol(256);
  if (have) put(0, 8 - have);
  std::uint32_t a = 1, b = 0;
  for (unsigned char c : in) a = (a + c) % 65521, b = (b + a) % 65521;
  for (std::uint32_t v : {b >> 8, b & 255, a >> 8, a & 255}) out += static_cast<char>(v);
  return out;
}
inline std::string png(const Picture& p, double dpi) {
  const auto be = [](std::uint32_t v) { return std::string{char(v >> 24), char(v >> 16), char(v >> 8), char(v)}; };
  std::string out = "\x89PNG\r\n\x1a\n", rows;
  const auto chunk = [&](const std::string& type, const std::string& body) { out += be(std::uint32_t(body.size())) + type + body + be(crc(type + body)); };
  chunk("IHDR", be(p.w) + be(p.h) + std::string("\x08\x06\0\0\0", 5));
  chunk("tEXt", std::string("Software\0PyToCPP", 16));
  chunk("pHYs", be(std::uint32_t(dpi / 0.0254 + 0.5)) + be(std::uint32_t(dpi / 0.0254 + 0.5)) + "\x01");
  const std::size_t line = std::size_t(p.w) * 4;
  for (int y = 0; y < p.h; ++y) {
    rows += y ? '\x02' : '\0';
    for (std::size_t i = 0; i < line; ++i) rows += char(p.rgba[y * line + i] - (y ? p.rgba[(y - 1) * line + i] : 0));
  }
  chunk("IDAT", packed(rows)), chunk("IEND", "");
  return out;
}

class Svg final : public Canvas {
 public:
  std::string body;
  using Canvas::Canvas;
  static std::string n(double v) {
    char t[32];
    std::snprintf(t, sizeof t, "%.4f", v);
    std::string s = t;
    while (s.back() == '0') s.pop_back();
    if (s.back() == '.') s.pop_back();
    return s == "-0" ? "0" : s;
  }
  static std::string hex(const Color& c) {
    char t[8];
    std::snprintf(t, sizeof t, "#%02x%02x%02x", int(c.r * 255 + .5), int(c.g * 255 + .5), int(c.b * 255 + .5));
    return t;
  }
  std::string clipped(const Box* c) {
    if (!c) return "";
    const std::string r = "x=\"" + n(c->x0) + "\" y=\"" + n(height - c->y1) + "\" width=\"" + n(c->w()) + "\" height=\"" + n(c->h()) + "\"";
    auto [it, fresh] = clips_.try_emplace(r, clips_.size());
    if (fresh) body += "<clipPath id=\"c" + std::to_string(it->second) + "\"><rect " + r + "/></clipPath>\n";
    return " clip-path=\"url(#c" + std::to_string(it->second) + ")\"";
  }
  void draw(const Path& p, const Color& fill, const Pen& pen, const Box* clip, Snap = Snap::Auto) override {
    if (p.ops.empty()) return;
    const std::string clip_text = clipped(clip);
    std::string d;
    std::size_t i = 0;
    for (Path::Op op : p.ops) {
      if (op == Path::Close) { d += "z"; continue; }
      d += "MLQC"[op];
      for (int k = op == Path::Cubic ? 3 : op == Path::Quad ? 2 : 1; k > 0; --k, ++i) d += n(p.pts[i].x) + " " + n(height - p.pts[i].y) + (k > 1 ? " " : "");
    }
    body += "<path d=\"" + d + "\" fill=\"" + (fill.a > 0 ? hex(fill) : "none") + "\"";
    if (fill.a > 0 && fill.a < 1) body += " fill-opacity=\"" + n(fill.a) + "\"";
    if (pen.width > 0) {
      body += " stroke=\"" + hex(pen.color) + "\" stroke-width=\"" + n(pen.width) + "\"";
      if (pen.color.a < 1) body += " stroke-opacity=\"" + n(pen.color.a) + "\"";
      if (pen.cap != Cap::Butt) body += pen.cap == Cap::Round ? " stroke-linecap=\"round\"" : " stroke-linecap=\"square\"";
      if (pen.join != Join::Miter) body += pen.join == Join::Round ? " stroke-linejoin=\"round\"" : " stroke-linejoin=\"bevel\"";
      if (!pen.dash.empty()) {
        body += " stroke-dasharray=\"";
        for (std::size_t k = 0; k < pen.dash.size(); ++k) body += (k ? "," : "") + n(pen.dash[k]);
        body += "\"";
      }
    }
    body += clip_text + "/>\n";
  }
  void image(const Picture& p, const Box& at, const Box* clip, bool) override {
    static constexpr char k[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    const std::string raw = png(p, 72), clip_text = clipped(clip);
    std::string text;
    for (std::size_t i = 0; i < raw.size(); i += 3) {
      std::uint32_t v = 0;
      for (int j = 0; j < 3; ++j) v = v << 8 | (i + j < raw.size() ? std::uint8_t(raw[i + j]) : 0);
      for (int j = 0; j < 4; ++j) text += i + j > raw.size() ? '=' : k[v >> (18 - 6 * j) & 63];
    }
    body += "<image x=\"" + n(at.x0) + "\" y=\"" + n(height - at.y1) + "\" width=\"" + n(at.w()) + "\" height=\"" + n(at.h()) +
            "\" preserveAspectRatio=\"none\" style=\"image-rendering:pixelated\"" + clip_text + " href=\"data:image/png;base64," + text + "\"/>\n";
  }
  std::string text() const {
    return "<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"" + n(width) + "pt\" height=\"" + n(height) +
           "pt\" viewBox=\"0 0 " + n(width) + " " + n(height) + "\">\n" + body + "</svg>\n";
  }

 private:
  std::map<std::string, std::size_t> clips_;
};

// ---- Letters ---------------------------------------------------------------------------------------------------
struct Glyph { Path path; double advance = 0; };            // 2048 units are the font size
enum class Face : char { Regular, Bold, Oblique };
namespace font {
inline int digit(char c) { return c - 35 - (c > 92); }
inline int number(const char*& p) { const int v = digit(p[0]) * 91 + digit(p[1]) - 91 * 91 / 2; return p += 2, v; }
inline const Glyph& glyph(Face face, char32_t code) {
  static const auto read = [](const char* p) {
    std::map<char32_t, Glyph> out;
    while (*p) {
      int c = number(p);
      c += digit(*p++) ? 8000 : 4000;
      Glyph g;
      g.advance = number(p);
      int x = 0, y = 0;
      Pt control;
      bool open = false;
      for (int k = number(p); k > 0; --k) {
        const int kind = digit(*p++);
        x += number(p), y += number(p);
        const Pt at{double(x), double(y)};
        if (kind == 0) { if (open) g.path.close(); g.path.move(at.x, at.y), open = true; }
        else if (kind == 1) g.path.line(at.x, at.y);
        else if (kind == 2) control = at;
        else g.path.quad(control, at);
      }
      if (open) g.path.close();
      out.emplace(char32_t(c), std::move(g));
    }
    return out;
  };
  static const std::map<char32_t, Glyph> faces[3] = {read(data::kRegular), read(data::kBold), read(data::kOblique)};
  const auto& table = faces[int(face)];
  if (auto it = table.find(code); it != table.end()) return it->second;
  if (face != Face::Regular) return glyph(Face::Regular, code);
  static const Glyph missing = [] { Glyph g; g.path = Path::rect(180, 0, 1040, 1460), g.path.add(Path::rect(280, 100, 940, 1360).map([](Pt p) { return Pt{1220 - p.x, p.y}; })), g.advance = 1229; return g; }();
  return missing;
}
inline double kern(char32_t a, char32_t b) {
  static const auto pairs = [] { std::map<std::pair<int, int>, int> m; for (const char* p = data::kKerning; *p;) { const int x = number(p), y = number(p); m[{x, y}] = number(p); } return m; }();
  const auto it = pairs.find({int(a), int(b)});
  return it == pairs.end() ? 0 : it->second;
}
inline std::vector<char32_t> codes(const std::string& s) {
  std::vector<char32_t> out;
  for (std::size_t i = 0; i < s.size();) {
    const unsigned char c = s[i];
    const int n = c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4;
    char32_t v = n == 1 ? c : c & (0xFF >> (n + 1));
    for (int k = 1; k < n && i + k < s.size(); ++k) v = v << 6 | (s[i + k] & 0x3F);
    out.push_back(v), i += n;
  }
  return out;
}
}  // namespace font

// A piece of text at the origin, in pixels; `up` and `down` from the baseline.
struct Run {
  Path path;
  double advance = 0, left = 0, right = 0, up = 0, down = 0;
  void measure() {
    const Box b = path.bounds();
    if (!b.empty()) left = b.x0, right = b.x1, up = std::max(b.y1, 0.0), down = std::max(-b.y0, 0.0);
  }
  void append(const Run& r, double dy = 0) { path.add(r.path.shifted(advance, dy)), advance += r.advance; }
};
inline Run letters(const std::vector<char32_t>& text, Face face, double px) {
  Run run;
  const double k = px / 2048;
  for (std::size_t i = 0; i < text.size(); ++i) {
    if (i && face == Face::Regular) run.advance += font::kern(text[i - 1], text[i]) * k;
    const Glyph& g = font::glyph(face, text[i]);
    const double x = run.advance;
    run.path.add(g.path.map([=](Pt p) { return Pt{p.x * k + x, p.y * k}; }));
    run.advance += g.advance * k;
  }
  run.measure();
  return run;
}

// The part of TeX between two $: letters, _ ^ {} \alpha \times \frac \sqrt \mathrm...
class Math {
 public:
  Math(const std::string& text) : s_(font::codes(text)), text_(text) {}
  Run run(double px) { Run r = list(px, Face::Oblique, false); r.measure(); return r; }

 private:
  std::vector<char32_t> s_;
  std::string text_;
  std::size_t i_ = 0;
  [[noreturn]] void bad(const std::string& what) { throw_error<ValueError>("PyToCPP's matplotlib cannot draw " + what + " in $" + text_ + "$"); }
  Run list(double px, Face face, bool group) {
    Run out;
    while (true) {
      if (i_ >= s_.size()) { if (group) bad("a missing }"); return out; }
      if (s_[i_] == '}') { if (!group) bad("a } without {"); ++i_; return out; }
      if (s_[i_] == ' ') { ++i_; continue; }
      Run base = s_[i_] == '^' || s_[i_] == '_' ? Run() : atom(px, face);
      base.measure();
      const double height = base.up;
      Run high, low;
      bool any = false;
      while (i_ < s_.size() && (s_[i_] == '^' || s_[i_] == '_')) {
        const bool up = s_[i_++] == '^';
        while (i_ < s_.size() && s_[i_] == ' ') ++i_;
        if (i_ >= s_.size()) bad("nothing after ^ or _");
        (up ? high : low) = atom(px * 0.7, face), any = true;
      }
      out.append(base);
      if (any) {
        const double at = out.advance + px * 0.03;
        out.path.add(high.path.shifted(at, std::max(height * 0.55, px * 0.38))), out.path.add(low.path.shifted(at, -px * 0.16));
        out.advance = at + std::max(high.advance, low.advance) + px * 0.05;
      }
    }
  }
  Run atom(double px, Face face) {
    const char32_t c = s_[i_++];
    if (c == '{') return list(px, face, true);
    if (c == '\\') return command(px, face);
    const bool letter = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= 0x3B1 && c <= 0x3C9);
    if (c == '-') return spaced(0x2212, px);
    if (c == '+' || c == '=' || c == '<' || c == '>') return spaced(c, px);
    return letters({c}, letter ? face : face == Face::Bold ? Face::Bold : Face::Regular, px);
  }
  Run spaced(char32_t c, double px) {
    Run r = letters({c}, Face::Regular, px);
    const bool first = i_ <= 1 || s_[i_ - 2] == '{' || s_[i_ - 2] == '^' || s_[i_ - 2] == '_';
    if (!first) r.path = r.path.shifted(px * 0.2, 0), r.advance += px * 0.4;
    return r;
  }
  Run command(double px, Face face) {
    std::string name;
    while (i_ < s_.size() && ((s_[i_] >= 'a' && s_[i_] <= 'z') || (s_[i_] >= 'A' && s_[i_] <= 'Z'))) name += char(s_[i_++]);
    Run space;
    if (name.empty()) {
      const char32_t c = i_ < s_.size() ? s_[i_++] : 0;
      if (c == ',' || c == ':' || c == ';' || c == ' ') return space.advance = px * (c == ' ' ? 0.33 : c == ';' ? 0.28 : 0.17), space;
      if (c == '{' || c == '}' || c == '%' || c == '$' || c == '_' || c == '#' || c == '&') return letters({c}, Face::Regular, px);
      bad("this command");
    }
    static const std::map<std::string, char32_t> signs = {
        {"alpha", 0x3B1}, {"beta", 0x3B2}, {"gamma", 0x3B3}, {"delta", 0x3B4}, {"epsilon", 0x3F5}, {"varepsilon", 0x3B5}, {"zeta", 0x3B6}, {"eta", 0x3B7},
        {"theta", 0x3B8}, {"iota", 0x3B9}, {"kappa", 0x3BA}, {"lambda", 0x3BB}, {"mu", 0x3BC}, {"nu", 0x3BD}, {"xi", 0x3BE}, {"pi", 0x3C0}, {"rho", 0x3C1},
        {"sigma", 0x3C3}, {"tau", 0x3C4}, {"upsilon", 0x3C5}, {"phi", 0x3D5}, {"varphi", 0x3C6}, {"chi", 0x3C7}, {"psi", 0x3C8}, {"omega", 0x3C9},
        {"Gamma", 0x393}, {"Delta", 0x394}, {"Theta", 0x398}, {"Lambda", 0x39B}, {"Xi", 0x39E}, {"Pi", 0x3A0}, {"Sigma", 0x3A3}, {"Phi", 0x3A6}, {"Psi", 0x3A8},
        {"Omega", 0x3A9}, {"cdot", 0x22C5}, {"infty", 0x221E}, {"partial", 0x2202}, {"nabla", 0x2207}, {"sum", 0x2211}, {"int", 0x222B}, {"degree", 0xB0},
        {"circ", 0xB0}, {"prime", 0x2032}, {"ldots", 0x2026}, {"dots", 0x2026}};
    static const std::map<std::string, char32_t> wide = {
        {"times", 0xD7}, {"pm", 0xB1}, {"leq", 0x2264}, {"le", 0x2264}, {"geq", 0x2265}, {"ge", 0x2265}, {"neq", 0x2260}, {"ne", 0x2260}, {"approx", 0x2248},
        {"to", 0x2192}, {"rightarrow", 0x2192}, {"leftarrow", 0x2190}, {"in", 0x2208}, {"div", 0xF7}};
    if (auto it = signs.find(name); it != signs.end()) return letters({it->second}, it->second >= 0x3B1 && it->second <= 0x3F5 ? face : Face::Regular, px);
    if (auto it = wide.find(name); it != wide.end()) return spaced(it->second, px);
    if (name == "quad") return space.advance = px, space;
    if (name == "left" || name == "right") return space;
    for (const char* f : {"sin", "cos", "tan", "exp", "log", "ln", "max", "min", "lim"}) if (name == f) { Run r = letters(font::codes(name), Face::Regular, px); r.advance += px * 0.15; return r; }
    const auto argument = [&](Face with, double size) { while (i_ < s_.size() && s_[i_] == ' ') ++i_; if (i_ >= s_.size()) bad("\\" + name + " without what it applies to"); Run r = atom(size, with); r.measure(); return r; };
    if (name == "mathrm" || name == "text" || name == "mathdefault" || name == "rm") return argument(Face::Regular, px);
    if (name == "mathbf") return argument(Face::Bold, px);
    if (name == "mathit") return argument(Face::Oblique, px);
    const double line = px * 0.06;
    if (name == "frac") {
      const Run a = argument(face, px * 0.75), b = argument(face, px * 0.75);
      const double w = std::max(a.advance, b.advance) + px * 0.1, axis = px * 0.29;
      Run r;
      r.path = a.path.shifted((w - a.advance) / 2 + px * 0.05, axis + px * 0.13 + a.down);
      r.path.add(b.path.shifted((w - b.advance) / 2 + px * 0.05, axis - px * 0.13 - b.up)), r.path.add(Path::rect(px * 0.05, axis - line / 2, w + px * 0.05, axis + line / 2));
      return r.advance = w + px * 0.1, r;
    }
    if (name == "sqrt") {
      const Run a = argument(face, px);
      const double top = std::max(a.up, px * 0.6) + px * 0.14, x = px * 0.5;
      Run r;
      std::vector<Poly> o;
      outline({{{px * 0.05, px * 0.28}, {px * 0.18, px * 0.34}, {px * 0.32, -a.down}, {x, top}, {x + a.advance + px * 0.08, top}}, false}, line, Cap::Butt, Join::Miter, o);
      for (const Poly& p : o) { for (std::size_t k = 0; k < p.p.size(); ++k) k ? r.path.line(p.p[k].x, p.p[k].y) : r.path.move(p.p[k].x, p.p[k].y); r.path.close(); }
      r.path.add(a.path.shifted(x + px * 0.04, 0));
      return r.advance = x + a.advance + px * 0.12, r;
    }
    bad("\\" + name);
  }
};
inline Run typeset(const std::string& text, Face face, double px) {
  int dollars = 0;
  for (std::size_t i = 0; i < text.size(); ++i) dollars += text[i] == '$' && (!i || text[i - 1] != '\\');
  if (dollars == 0 || dollars % 2) {
    std::string plain;
    for (std::size_t i = 0; i < text.size(); ++i) if (text[i] != '\\' || i + 1 >= text.size() || text[i + 1] != '$') plain += text[i];
    return letters(font::codes(plain), face, px);
  }
  Run out;
  std::string part;
  bool math = false;
  for (std::size_t i = 0; i <= text.size(); ++i) {
    if (i == text.size() || text[i] == '$') {
      if (!part.empty()) out.append(math ? Math(part).run(px) : letters(font::codes(part), face, px));
      part.clear(), math = !math;
    } else part += text[i];
  }
  out.measure();
  return out;
}

struct TextStyle {
  double size = 10;                                         // points
  Face face = Face::Regular;
  Color color;
  double rotation = 0;                                      // degrees
  std::string ha = "left", va = "baseline";
  bool anchor = false;                                      // rotation_mode="anchor"
};
struct Laid { Path path; Box box; };                        // several lines, aligned and turned
inline Laid lay_out(const Canvas& c, const std::string& text, const TextStyle& st, double x, double y) {
  const double px = c.pt(st.size), spacing = 1.2;
  const Run lp = letters({'l', 'p'}, st.face, px);
  std::vector<Run> lines;
  std::vector<double> ys;
  double wide = 0, at = 0, bottom = 0, first = 0;
  for (std::size_t from = 0; from <= text.size();) {
    std::size_t to = text.find('\n', from);
    if (to == std::string::npos) to = text.size();
    Run r = typeset(text.substr(from, to - from), st.face, px);
    const double up = std::max(r.up, lp.up), down = std::max(r.down, lp.down);
    if (lines.empty()) at = -up, first = up;
    else at -= std::max(lp.up * spacing, up * spacing);
    wide = std::max(wide, r.right - r.left), ys.push_back(at), bottom = at - down;
    if (to < text.size()) at -= down;
    lines.push_back(std::move(r)), from = to + 1;
  }
  Path all;
  for (std::size_t i = 0; i < lines.size(); ++i) {
    const double w = lines[i].right - lines[i].left;
    all.add(lines[i].path.shifted((st.ha == "center" ? (wide - w) / 2 : st.ha == "right" ? wide - w : 0) , ys[i]));
  }
  const double t = st.rotation * M_PI / 180, cs = std::cos(t), sn = std::sin(t);
  const auto turn = [=](Pt p) { return Pt{p.x * cs - p.y * sn, p.x * sn + p.y * cs}; };
  Box b;
  for (Pt p : {Pt{0, 0}, Pt{wide, 0}, Pt{wide, bottom}, Pt{0, bottom}}) { const Pt q = turn(p); b.add(q.x, q.y); }
  double ox, oy;
  if (st.anchor) {
    const Pt q = turn({st.ha == "center" ? wide / 2 : st.ha == "right" ? wide : 0,
                       st.va == "center" ? bottom / 2 : st.va == "top" ? 0 : st.va == "baseline" ? ys.back() : st.va == "center_baseline" ? -first / 2 : bottom});
    ox = q.x, oy = q.y;
  } else {
    ox = st.ha == "center" ? (b.x0 + b.x1) / 2 : st.ha == "right" ? b.x1 : b.x0;
    oy = st.va == "center" ? (b.y0 + b.y1) / 2 : st.va == "top" ? b.y1 : st.va == "baseline" ? b.y0 + (ys.back() - bottom) : st.va == "center_baseline" ? b.y0 + b.h() - first / 2 : b.y0;
  }
  double dx = x - ox, dy = y - oy;
  if (std::fmod(st.rotation, 90) == 0) dx = std::round(dx), dy = std::round(dy);
  return {all.map(turn).shifted(dx, dy), {b.x0 + dx, b.y0 + dy, b.x1 + dx, b.y1 + dy}};
}
inline Box write(Canvas& c, const std::string& text, const TextStyle& st, double x, double y, const Box* clip = nullptr) {
  if (text.empty()) return {};
  const Laid l = lay_out(c, text, st, x, y);
  if (auto* m = dynamic_cast<Measure*>(&c)) m->take(l.box, 0, clip);
  else c.draw(l.path, st.color, {}, clip, Snap::Off);
  return l.box;
}
}  // namespace py::mpl
