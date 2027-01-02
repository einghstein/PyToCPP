// pygame.draw.  The shapes consist of exactly the pixels that pygame draws: circles and ellipses
// by the midpoint method, lines by Bresenham's, smooth lines by Xiaolin Wu's.
#pragma once

#include "mod_pygame_surface.hpp"

namespace py::pygame::core {

// Draws inside the clipping area and remembers the box around everything drawn.
class Pen {
 public:
  Pen(SDL_Surface* s, Uint32 color) : s_(s), color_(color), lock_(s), clip_(s->clip_rect) {}

  bool inside(int x, int y) const { return x >= clip_.x && y >= clip_.y && x < clip_.x + clip_.w && y < clip_.y + clip_.h; }
  void dot(int x, int y) {
    if (inside(x, y)) set_pixel(s_, x, y, color_), mark(x, y);
  }
  void row(int x1, int y, int x2) {  // from x1 to x2, in any order
    if (x1 > x2) std::swap(x1, x2);
    if (y < clip_.y || y >= clip_.y + clip_.h) return;
    x1 = std::max(x1, clip_.x), x2 = std::min(x2, clip_.x + clip_.w - 1);
    if (x1 > x2) return;
    mark(x1, y), mark(x2, y);
    if (s_->format->BytesPerPixel == 4) std::fill_n(reinterpret_cast<Uint32*>(core::row(s_, y)) + x1, x2 - x1 + 1, color_);
    else for (int x = x1; x <= x2; ++x) set_pixel(s_, x, y, color_);
  }
  void column(int x, int y1, int y2) {
    y1 = std::max(y1, clip_.y), y2 = std::min(y2, clip_.y + clip_.h - 1);
    if (y1 > y2 || x < clip_.x || x >= clip_.x + clip_.w) return;
    mark(x, y1), mark(x, y2);
    if (s_->format->BytesPerPixel == 4) for (Uint8* at = core::row(s_, y1) + static_cast<std::ptrdiff_t>(x) * 4; y1 <= y2; ++y1, at += s_->pitch) std::memcpy(at, &color_, 4);
    else for (int y = y1; y <= y2; ++y) set_pixel(s_, x, y, color_);
  }

  void line(int x1, int y1, int x2, int y2, int width = 1) {
    if (width == 1 && y1 == y2) return row(x1, y1, x2);
    if (width == 1 && x1 == x2) return column(x1, std::min(y1, y2), std::max(y1, y2));
    Cell a{x1, y1}, b{x2, y2};
    if (!shorten(a, b)) return;
    if (width == 1) {
      steps(a, b, {std::abs(b.x - a.x), std::abs(b.y - a.y)}, [&](int x, int y) {
        dot(x, y);
        return x != b.x || y != b.y;
      });
      return;
    }
    // Only where a thick line starts is moved to the clipping area.  Its slope stays, and it goes on
    // as long as its pen, a stroke across the direction it mostly runs in, can be seen.
    const Cell slope{std::abs(x2 - x1), std::abs(y2 - y1)};
    const bool level = slope.y >= slope.x, point = a.x == b.x && a.y == b.y;
    const int low = level ? clip_.y : clip_.x, high = low + (level ? clip_.h : clip_.w);
    if (point && (level ? a.y : a.x) == high) return;
    const int before = (width - 1) / 2, last = width / 2 >= (level ? clip_.w : clip_.h) ? (level ? b.y : b.x) : (level ? y2 : x2);
    steps(a, {x2, y2}, slope, [&](int x, int y) {
      if (level) row(x - before, y, x - before + width - 1);
      else if (x >= clip_.x && x < clip_.x + clip_.w) column(x, y - before, y - before + width - 1);
      const int now = level ? y : x;
      return now != last && now >= low && now <= high;
    });
  }

  void polygon(const std::vector<Cell>& points) {
    const auto [low, high] = std::minmax_element(points.begin(), points.end(), [](const Cell& a, const Cell& b) { return a.y < b.y; });
    const int top = low->y, bottom = high->y;
    const std::size_t n = points.size();
    if (top == bottom) {
      const auto [left, right] = std::minmax_element(points.begin(), points.end(), [](const Cell& a, const Cell& b) { return a.x < b.x; });
      return row(left->x, top, right->x);
    }
    std::vector<int> cuts;
    for (int y = std::max(top, clip_.y); y <= std::min(bottom, clip_.y + clip_.h - 1); ++y) {
      cuts.clear();
      for (std::size_t i = 0; i < n; ++i) {
        Cell a = points[i ? i - 1 : n - 1], b = points[i];
        if (a.y == b.y) continue;
        if (a.y > b.y) std::swap(a, b);
        if (!((y >= a.y && y < b.y) || (y == bottom && b.y == bottom))) continue;
        const long long run = (static_cast<long long>(y) - a.y) * (static_cast<long long>(b.x) - a.x), rise = static_cast<long long>(b.y) - a.y;
        cuts.push_back(static_cast<int>((run + a.x * rise) / rise));  // cut off towards zero
      }
      std::sort(cuts.begin(), cuts.end());
      for (std::size_t i = 0; i + 1 < cuts.size(); i += 2) row(cuts[i], y, cuts[i + 1]);
    }
    for (std::size_t i = 0; i < n; ++i) {  // level edges in between
      const Cell a = points[i ? i - 1 : n - 1], b = points[i];
      if (a.y == b.y && b.y > top && b.y < bottom) row(a.x, b.y, b.x);
    }
  }

  void disc(int cx, int cy, int r) {
    octant(r, [&](int x, int y) {
      row(cx - x, cy + y - 1, cx + x - 1), row(cx - x, cy - y, cx + x - 1);
      row(cx - y, cy + x - 1, cx + y - 1), row(cx - y, cy - x, cx + y - 1);
    });
  }
  void thin_circle(int cx, int cy, int r, int quarters = 15) {
    octant(r, [&](int x, int y) {
      for (int i = 0; i < 2; ++i, std::swap(x, y)) {
        if (quarters & 1) dot(cx + x - 1, cy - y);  // top right, top left, bottom left, bottom right
        if (quarters & 2) dot(cx - x, cy - y);
        if (quarters & 4) dot(cx - x, cy + y - 1);
        if (quarters & 8) dot(cx + x - 1, cy + y - 1);
      }
    });
  }
  // A quarter of a disc, or with a width of a ring, for the corner of a rectangle.
  void quarter(int cx, int cy, int r, int width, int which) {
    if (r <= 0) return;
    const auto right = [&](int x) { return which & 9 ? cx + x - 1 : cx - x; };
    const auto down = [&](int y) { return which & 12 ? cy + y - 1 : cy - y; };
    if (r == 1) return dot(right(1), down(1));
    if (!width) return octant(r, [&](int x, int y) {
      for (int i = 0; i < 2; ++i, std::swap(x, y)) which & 12 ? column(right(x), cy, cy + y - 1) : column(right(x), cy - y, cy);
    });
    int inner = r - width, f = 1 - inner, dx = 0, dy = -2 * inner, thick = width;
    octant(r, [&](int x, int y) {
      if (f >= 0) --inner, dy += 2, f += dy;
      dx += 2, f += dx + 1;
      if (width > 1) thick = y - inner;
      for (int i = 0; i < thick; ++i)
        if (y - i >= x) dot(right(x), down(y - i)), dot(right(y - i), down(x));
    });
  }

  void ellipse(const SDL_Rect& r, int thick) {
    if (r.w == 1 && r.h > 0) return column(r.x, r.y, r.y + r.h - 1);
    if (r.h == 1 && r.w > 0) return row(r.x, r.y, r.x + r.w - 1);
    const int w = r.w / 2, h = r.h / 2;
    oval(r.x + w, r.y + h, w, h, thick, 1 - r.w % 2, 1 - r.h % 2, false);
  }
  void ring(int cx, int cy, int r, int thick) { oval(cx, cy, r, r, thick, 1, 1, true); }

  void arc(int cx, int cy, int rx, int ry, double from, double to) {
    const int less = std::min(rx, ry);
    if (less == 1) return;  // pygame does not show arcs this thin
    const double step = less < 1 ? 1.0 : std::max(std::asin(2.0 / less), 0.05);
    const auto at = [&](double a) { return Cell{static_cast<int>(cx + std::cos(a) * rx), static_cast<int>(cy - std::sin(a) * ry)}; };
    Cell last = at(from);
    const auto join = [&](const Cell& next) {
      steps(last, next, {std::abs(next.x - last.x), std::abs(next.y - last.y)}, [&](int x, int y) {
        dot(x, y);
        return x != next.x || y != next.y;
      });
      last = next;
    };
    for (double a = from + step; a <= to; a += step) join(at(a));
    join(at(to));
  }

  void smooth(float x1, float y1, float x2, float y2);

  Ref<Rect> area(int x, int y) const {  // what a draw function returns; (x, y) when nothing was drawn
    if (right_ < left_) return Rect::of({x, y, 0, 0});
    return Rect::of({left_, top_, right_ - left_ + 1, bottom_ - top_ + 1});
  }

 private:
  SDL_Surface* s_;
  Uint32 color_;
  Pixels lock_;
  SDL_Rect clip_;
  int left_ = INT_MAX, top_ = INT_MAX, right_ = INT_MIN, bottom_ = INT_MIN;

  void mark(int x, int y) {
    left_ = std::min(left_, x), right_ = std::max(right_, x);
    top_ = std::min(top_, y), bottom_ = std::max(bottom_, y);
  }
  // Moves the ends of a line to the clipping area, one pixel further on the right and at the bottom.
  bool shorten(Cell& from, Cell& to) const {
    __extension__ using Wide = __int128;
    const Cell a = from, b = to;
    const int left = clip_.x, top = clip_.y, right = clip_.x + clip_.w, bottom = clip_.y + clip_.h;
    const Wide dx = static_cast<Wide>(b.x) - a.x, dy = static_cast<Wide>(b.y) - a.y;
    int before = 0, behind = 0;
    for (const Cell c : {Cell{left, top}, Cell{right, top}, Cell{left, bottom}, Cell{right, bottom}}) {
      const Wide side = dx * (static_cast<Wide>(c.y) - a.y) - dy * (static_cast<Wide>(c.x) - a.x);
      before += side < 0, behind += side > 0;
    }
    if (before == 4 || behind == 4) return false;
    const auto away = [&](const Cell& c) { return (c.x < left ? 1 : c.x > right ? 2 : 0) | (c.y < top ? 4 : c.y > bottom ? 8 : 0); };
    // how far along the other direction, to the nearest pixel, a half counts down
    const auto share = [](Wide n, Wide d) {
      if (d < 0) n = -n, d = -d;
      return static_cast<int>(n < 0 ? -((-2 * n + d - 1) / (2 * d)) : (2 * n + d - 1) / (2 * d));
    };
    const bool wide = (dx < 0 ? -dx : dx) > (dy < 0 ? -dy : dy);
    for (int turn = 0; turn < 8; ++turn) {
      const int first = away(from), second = away(to);
      if (!first && !second) return true;
      if (first & second) return false;
      const int out = first ? first : second;
      Cell c;
      if ((out & 12) && (wide || !(out & 3))) c.y = out & 4 ? top : bottom, c.x = b.x + share(-dx * (static_cast<Wide>(c.y) - b.y), -dy);
      else c.x = out & 1 ? left : right, c.y = b.y + share(-dy * (static_cast<Wide>(c.x) - b.x), -dx);
      (first ? from : to) = c;
    }
    return false;
  }
  // Bresenham's steps along a slope, until `f` says stop.
  template <class F>
  static void steps(Cell at, const Cell& to, const Cell& slope, F f) {
    const int sx = at.x < to.x ? 1 : -1, sy = at.y < to.y ? 1 : -1;
    long long off = (slope.x > slope.y ? slope.x : -slope.y) / 2;
    while (f(at.x, at.y)) {
      const long long was = off;
      if (was > -slope.x) off -= slope.y, at.x += sx;
      if (was < slope.y) off += slope.x, at.y += sy;
    }
  }
  // The points of an eighth of a circle, counted from 1.
  template <class F>
  static void octant(int r, F f) {
    int off = 1 - r, dx = 0, dy = -2 * r, x = 0, y = r;
    while (x < y) {
      if (off >= 0) --y, dy += 2, off += dy;
      ++x, dx += 2, off += dx + 1;
      f(x, y);
    }
  }
  // Rows of half an ellipse from the top down: f(y, first x, last x) for the pixels on its border.
  // The inner border of a ring moves only from row to row, so it can stay in the flat part longer.
  template <class F>
  static void border(int w, int h, bool ties, bool inner, F f) {
    const double ww = static_cast<double>(w) * w, hh = static_cast<double>(h) * h;
    double dx = 0, dy = 2 * ww * h, flat = hh - ww * h + 0.25 * ww, steep = 0;
    int x = 0, y = h;
    bool turned = false;
    const auto still_flat = [&] { return !turned && (dx < dy || (ties && dx == dy)); };
    while (y >= 0) {
      const int first = x;
      if (still_flat()) {
        while (flat < 0 && (inner || still_flat())) ++x, dx += 2 * hh, flat += dx + hh;
        f(y, first, x);
        if (inner || still_flat()) {
          ++x, --y, dx += 2 * hh, dy -= 2 * ww, flat += dx - dy + hh;
          continue;
        }
      } else {
        f(y, first, x);
      }
      if (!turned) turned = true, steep = hh * (x + 0.5) * (x + 0.5) + ww * (y - 1.0) * (y - 1.0) - ww * hh;
      --y;
      if (steep > 0) dy -= 2 * ww, steep += ww - dy;
      else ++x, dx += 2 * hh, dy -= 2 * ww, steep += dx - dy + ww;
    }
  }
  void oval(int cx, int cy, int w, int h, int thick, int even_w, int even_h, bool ties) {
    std::vector<int> hole;
    if (thick) {
      hole.assign(static_cast<std::size_t>(h - thick) + 2, 0);
      border(w - thick + 1, h - thick + 1, false, true, [&](int y, int first, int) { hole[static_cast<std::size_t>(y)] = first; });
    }
    border(w, h, ties, false, [&](int y, int, int x) {
      for (const int at : {cy - y, cy + y - even_h}) {
        if (!thick || y > h - thick) {
          row(cx - x, at, cx + x - even_w);
        } else {
          const int in = hole[static_cast<std::size_t>(y)];
          row(cx - x, at, cx - in), row(cx + in - even_w, at, cx + x - even_w);
        }
      }
    });
  }
};

// A line of any slope between two points that are not whole numbers.  Every pixel gets as much of
// the colour as the line covers of it.
inline void Pen::smooth(float x1, float y1, float x2, float y2) {
  SDL_Color c;
  SDL_GetRGBA(color_, s_->format, &c.r, &c.g, &c.b, &c.a);
  bool steep = false;
  const auto mix = [&](int x, int y, float part) {
    if (steep) std::swap(x, y);
    if (!inside(x, y)) return;
    const SDL_Color old = color_at(s_, x, y);
    const auto each = [&](Uint8 to, Uint8 from) { return static_cast<Uint8>(static_cast<int>(part * static_cast<float>(to) + (1 - part) * static_cast<float>(from))); };
    set_pixel(s_, x, y, mapped(s_, {each(c.r, old.r), each(c.g, old.g), each(c.b, old.b), each(c.a, old.a)}));
    mark(x, y);
  };
  float dx = x2 - x1, dy = y2 - y1;
  if (std::fabs(dx) < 0.0001 && std::fabs(dy) < 0.0001) return mix(static_cast<int>(std::floor(x1 + 0.5)), static_cast<int>(std::floor(y1 + 0.5)), 1);
  float left = static_cast<float>(clip_.x) - 1.0f, right = left + static_cast<float>(clip_.w) + 1.0f;
  float top = static_cast<float>(clip_.y) - 1.0f, bottom = top + static_cast<float>(clip_.h) + 1.0f;
  steep = std::fabs(dx) < std::fabs(dy);
  if (steep) std::swap(x1, y1), std::swap(x2, y2), std::swap(dx, dy), std::swap(left, top), std::swap(right, bottom);
  if (dx < 0) std::swap(x1, x2), std::swap(y1, y2), dx = -dx, dy = -dy;
  if (x2 <= left || x1 >= right) return;
  const float slope = dy / dx;
  if (x1 < left) y1 += slope * (left - x1), x1 = left;
  if (x2 > right) y2 += slope * (right - x2), x2 = right;
  if (slope > 0.0f) {
    if (y2 <= top || y1 >= bottom) return;
    if (y1 < top) x1 += (top - y1) / slope, y1 = top;
    if (y2 > bottom) x2 += (bottom - y2) / slope, y2 = bottom;
  } else {
    if (y1 <= top || y2 >= bottom) return;
    if (y1 > bottom) x1 += (bottom - y1) / slope, y1 = bottom;
    if (y2 < top) x2 += (top - y2) / slope, y2 = top;
  }
  y1 += 1.0f, y2 += 1.0f;  // never negative, so a cast rounds down; pixels go one higher
  const auto both = [&](int x, float y, float part) {
    const int whole = static_cast<int>(y);
    const float below = y - static_cast<float>(whole);
    if (static_cast<float>(whole) < y) mix(x, whole, below * part);
    mix(x, whole - 1, (1 - below) * part);
  };
  int from = static_cast<int>(x1), to = static_cast<int>(std::ceil(x2));
  float y = y1 + slope * (static_cast<float>(from) - x1);
  if (x2 > left + 1.0f) both(from, y, 1 + static_cast<float>(from) - x1), y += slope, ++from;
  if (x1 < right - 1.0f) both(to, y2 + slope * (static_cast<float>(to) - x2), 1 - static_cast<float>(to) + x2);
  for (int x = from; x < to; ++x, y += slope) both(x, y, 1);
}

template <class P>
Cell draw_point(const P& point, const char* name) {
  Cell c;
  if (!read_cell(point, c)) throw_type_error("invalid " + std::string(name) + " argument");
  return c;
}
inline SDL_Surface* target(const Ref<Surface>& s) {
  if (!s) throw_type_error("argument 1 must be pygame.surface.Surface, not None");
  SDL_Surface* to = s->get();
  if (to->format->BytesPerPixel <= 0 || to->format->BytesPerPixel > 4) throw_error<ValueError>("unsupported surface bit depth");
  return to;
}
template <class S, class F>
void each_point(const S& points, F f) {
  if constexpr (requires { items_of(points); }) {
    if (!is_none(points)) {
      for (std::size_t i = 0, n = items_of(points).size(); i < n; ++i) {
        if (i >= items_of(points).size()) throw_error<IndexError>("list index out of range");  // __float__ changed the list
        const auto one = items_of(points)[i];
        Point p;
        if (!read_point(one, p)) throw_type_error("points must be number pairs");
        f(p);
      }
      return;
    }
  }
  const Any all(points);
  if (!is_sequence(all)) throw_type_error("points argument must be a sequence of number pairs");
  for (std::int64_t i = 0, n = length(all); i < n; ++i) {
    Point p;
    if (!any_point(item(all, i), p)) throw_type_error("points must be number pairs");
    f(p);
  }
}
}  // namespace py::pygame::core

namespace py::pygame_draw {
using pygame::Rect;
using pygame::Surface;
using pygame::core::Cell;
using pygame::core::cut;
using pygame::core::Pen;
using pygame::core::Point;
using pygame::core::read_mapped;

template <class C, class R>
Ref<Rect> rect(const Ref<Surface>& surface, const C& color, const R& rect, const Int& width = 0, const Int& border_radius = 0,
               const Int& border_top_left_radius = -1, const Int& border_top_right_radius = -1, const Int& border_bottom_left_radius = -1,
               const Int& border_bottom_right_radius = -1) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  SDL_Rect r;
  if (!pygame::core::read_rect(rect, r)) throw_type_error("rect argument is invalid");
  int w = pygame::core::narrow(width);
  const int radius = pygame::core::narrow(border_radius);
  int tl = pygame::core::narrow(border_top_left_radius), tr = pygame::core::narrow(border_top_right_radius);
  int bl = pygame::core::narrow(border_bottom_left_radius), br = pygame::core::narrow(border_bottom_right_radius);
  if (w < 0) return Rect::of({r.x, r.y, 0, 0});
  if ((radius <= 0 && tl <= 0 && tr <= 0 && bl <= 0 && br <= 0) || std::abs(r.w) < 2 || std::abs(r.h) < 2) {
    if (r.w < 0 || r.h < 0) return Rect::of({r.x, r.y, 0, 0});
    SDL_Rect in;
    if (!SDL_IntersectRect(&r, &s->clip_rect, &in)) return Rect::of({r.x, r.y, 0, 0});
    if (w > 0 && w * 2 < std::min(in.w, in.h)) {
      Pen pen(s, v);
      for (int i = 0; i < w; ++i) pen.row(r.x, r.y + i, r.x + r.w - 1), pen.row(r.x, r.y + r.h - 1 - i, r.x + r.w - 1);
      for (int y = r.y + w; y < r.y + r.h - w; ++y) pen.row(r.x, y, r.x + w - 1), pen.row(r.x + r.w - w, y, r.x + r.w - 1);
    } else {
      pygame::core::fill_box(s, in, v);
    }
    return Rect::of(in);
  }
  r = pygame::core::normalized(r);
  if (w > r.w / 2 || w > r.h / 2) w = std::max(r.w / 2, r.h / 2);
  const int x1 = r.x, y1 = r.y, x2 = r.x + r.w - 1, y2 = r.y + r.h - 1;
  for (int* corner : {&tl, &tr, &bl, &br})
    if (*corner < 0) *corner = radius;
  if (tl + tr > r.w || bl + br > r.w || tl + bl > r.h || tr + br > r.h) {
    const auto share = [](int have, int want) { return static_cast<float>(have) / static_cast<float>(want); };
    const float f = std::min({share(r.w, tl + tr), share(r.h, tl + bl), share(r.w, bl + br), share(r.h, tr + br)});
    for (int* corner : {&tl, &tr, &bl, &br}) *corner = static_cast<int>(static_cast<float>(*corner) * f);
  }
  Pen pen(s, v);
  if (!w) {
    pen.polygon({{x1, y1 + tl}, {x1 + tl, y1}, {x2 - tr, y1}, {x2, y1 + tr}, {x2, y2 - br}, {x2 - br, y2}, {x1 + bl, y2}, {x1, y2 - bl}});
  } else {
    const int first = (w - 1) / 2, last = w / 2;
    if (x1 + tl == x2 - tr) pen.column(x1 + tl, y1, y1 + w - 1);
    else pen.line(x1 + tl, y1 + first, x2 - tr, y1 + first, w);
    if (y1 + tl == y2 - bl) pen.row(x1, y1 + tl, x1 + w - 1);
    else pen.line(x1 + first, y1 + tl, x1 + first, y2 - bl, w);
    if (x1 + bl == x2 - br) pen.column(x1 + bl, y2 - w + 1, y2);
    else pen.line(x1 + bl, y2 - last, x2 - br, y2 - last, w);
    if (y1 + tr == y2 - br) pen.row(x2 - w + 1, y1 + tr, x2);
    else pen.line(x2 - last, y1 + tr, x2 - last, y2 - br, w);
  }
  pen.quarter(x2 - tr + 1, y1 + tr, tr, w, 1);
  pen.quarter(x1 + tl, y1 + tl, tl, w, 2);
  pen.quarter(x1 + bl, y2 - bl + 1, bl, w, 4);
  pen.quarter(x2 - br + 1, y2 - br + 1, br, w, 8);
  return pen.area(r.x, r.y);
}

template <class C, class P, class R>
Ref<Rect> circle(const Ref<Surface>& surface, const C& color, const P& center, const R& radius, const Int& width = 0,
                 const Any& draw_top_right = None, const Any& draw_top_left = None, const Any& draw_bottom_left = None,
                 const Any& draw_bottom_right = None) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  Cell c;
  double real;
  if (!pygame::core::read_cell(center, c)) throw_type_error("center argument must be a pair of numbers");
  if (!pygame::core::read_float(radius, real)) throw_type_error("radius argument must be a number");
  const int r = cut(real);
  int w = pygame::core::narrow(width);
  if (r < 1 || w < 0) return Rect::of({c.x, c.y, 0, 0});
  if (w > r) w = r;
  Pen pen(s, v);
  const SDL_Rect& clip = s->clip_rect;
  if (c.x > clip.x + clip.w + r || c.x < clip.x - r || c.y > clip.y + clip.h + r || c.y < clip.y - r) return Rect::of({c.x, c.y, 0, 0});
  const int quarters = (bool_(draw_top_right) ? 1 : 0) | (bool_(draw_top_left) ? 2 : 0) | (bool_(draw_bottom_left) ? 4 : 0) | (bool_(draw_bottom_right) ? 8 : 0);
  if (quarters) {
    for (const int one : {1, 2, 4, 8})
      if (quarters & one) pen.quarter(c.x, c.y, r, w, one);
  } else if (!w || w == r) {
    pen.disc(c.x, c.y, r);
  } else if (w == 1) {
    pen.thin_circle(c.x, c.y, r);
  } else {
    pen.ring(c.x, c.y, r, w);
  }
  return pen.area(c.x, c.y);
}

template <class C, class R>
Ref<Rect> ellipse(const Ref<Surface>& surface, const C& color, const R& rect, const Int& width = 0) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  SDL_Rect r;
  if (!pygame::core::read_rect(rect, r)) throw_type_error("rect argument is invalid");
  const int w = pygame::core::narrow(width);
  if (w < 0 || r.w < 0 || r.h < 0) return Rect::of({r.x, r.y, 0, 0});
  Pen pen(s, v);
  pen.ellipse(r, w * 2 >= std::min(r.w, r.h) ? 0 : w);
  return pen.area(r.x, r.y);
}

template <class C, class R, class A, class B>
Ref<Rect> arc(const Ref<Surface>& surface, const C& color, const R& rect, const A& start_angle, const B& stop_angle, const Int& width = 1) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  SDL_Rect r;
  double from, to;
  if (!pygame::core::read_rect(rect, r)) throw_type_error("rect argument is invalid");
  if (!pygame::core::read_float(start_angle, from)) throw_type_error("start_angle argument must be a number");
  if (!pygame::core::read_float(stop_angle, to)) throw_type_error("stop_angle argument must be a number");
  int w = pygame::core::narrow(width);
  if (w < 0) return Rect::of({r.x, r.y, 0, 0});
  w = std::min(w, std::min(r.w, r.h) / 2);
  if (to < from) to += 2 * M_PI;
  Pen pen(s, v);
  if (!(to > from)) w = 0;
  for (int i = 0; i < w; ++i) {
    pen.arc(r.x + r.w / 2, r.y + r.h / 2, r.w / 2 - i, r.h / 2 - i, from, to);
    if (w > 1) pen.arc(r.x + r.w / 2 - 1, r.y + r.h / 2 - 1, r.w / 2 - i - 1, r.h / 2 - i - 1, from, to);  // fills the gaps between the rings
  }
  return pen.area(r.x, r.y);
}

template <class C, class A, class B>
Ref<Rect> line(const Ref<Surface>& surface, const C& color, const A& start_pos, const B& end_pos, const Int& width = 1) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  const Cell a = pygame::core::draw_point(start_pos, "start_pos"), b = pygame::core::draw_point(end_pos, "end_pos");
  const int w = pygame::core::narrow(width);
  if (w < 1) return Rect::of({a.x, a.y, 0, 0});
  Pen pen(s, v);
  pen.line(a.x, a.y, b.x, b.y, w);
  return pen.area(a.x, a.y);
}
template <class C, class P>
Ref<Rect> lines(const Ref<Surface>& surface, const C& color, const Any& closed, const P& points, const Int& width = 1) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  std::vector<Cell> all;
  pygame::core::each_point(points, [&](Point p) { all.push_back({cut(p.x), cut(p.y)}); });
  if (all.size() < 2) throw_error<ValueError>("points argument must contain 2 or more points");
  const int w = pygame::core::narrow(width);
  if (w < 1) return Rect::of({all[0].x, all[0].y, 0, 0});
  Pen pen(s, v);
  for (std::size_t i = 1; i < all.size(); ++i) pen.line(all[i - 1].x, all[i - 1].y, all[i].x, all[i].y, w);
  if (bool_(closed) && all.size() > 2) pen.line(all.back().x, all.back().y, all[0].x, all[0].y, w);
  return pen.area(all[0].x, all[0].y);
}
template <class C, class P>
Ref<Rect> polygon(const Ref<Surface>& surface, const C& color, const P& points, const Int& width = 0) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  std::vector<Cell> all;
  pygame::core::each_point(points, [&](Point p) { all.push_back({cut(p.x), cut(p.y)}); });
  const int w = pygame::core::narrow(width);
  if (w && all.size() > 2) return lines(surface, color, true, points, width);
  if (all.size() < 3) throw_error<ValueError>("points argument must contain more than 2 points");
  Pen pen(s, v);
  pen.polygon(all);
  return pen.area(all[0].x, all[0].y);
}

template <class C, class A, class B>
Ref<Rect> aaline(const Ref<Surface>& surface, const C& color, const A& start_pos, const B& end_pos, const Any& = None) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  Point a, b;
  if (!pygame::core::read_point(start_pos, a)) throw_type_error("invalid start_pos argument");
  if (!pygame::core::read_point(end_pos, b)) throw_type_error("invalid end_pos argument");
  Pen pen(s, v);
  pen.smooth(static_cast<float>(a.x), static_cast<float>(a.y), static_cast<float>(b.x), static_cast<float>(b.y));
  return pen.area(cut(a.x), cut(a.y));
}
template <class C, class P>
Ref<Rect> aalines(const Ref<Surface>& surface, const C& color, const Any& closed, const P& points, const Any& = None) {
  SDL_Surface* s = pygame::core::target(surface);
  const Uint32 v = read_mapped(s, color);
  std::vector<Point> all;
  pygame::core::each_point(points, [&](Point p) { all.push_back(p); });
  if (all.size() < 2) throw_error<ValueError>("points argument must contain 2 or more points");
  Pen pen(s, v);
  const auto join = [&](const Point& a, const Point& b) {
    pen.smooth(static_cast<float>(a.x), static_cast<float>(a.y), static_cast<float>(b.x), static_cast<float>(b.y));
  };
  for (std::size_t i = 1; i < all.size(); ++i) join(all[i - 1], all[i]);
  if (bool_(closed) && all.size() > 2) join(all.back(), all[0]);
  return pen.area(cut(all[0].x), cut(all[0].y));
}
}  // namespace py::pygame_draw
