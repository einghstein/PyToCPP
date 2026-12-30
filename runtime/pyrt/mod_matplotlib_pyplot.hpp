// matplotlib.pyplot: the functions of the stub, the current figure and axes, and the window of show().
#pragma once

#include <dlfcn.h>
#include <unistd.h>

#include "mod_matplotlib_axes.hpp"

namespace py::mpl {
template <class Xs>
Args_ items_of(const Xs& xs) { return read_all(xs); }
template <class... A>
Args_ args_of(const A&... a) { return {read(a)...}; }

struct State {                                              // what pyplot remembers
  std::map<int, Ref<Figure>> figures;
  int now = 0;
  bool quiet = false;                                       // matplotlib.use("Agg")
};
inline State& state() { static State s; return s; }

// ---- The window of show() ---------------------------------------------------------------------------------
// SDL2 is opened when a window is wanted, so that programs that only save pictures do not need it.
class Window {
 public:
  static void run(const std::vector<Ref<Figure>>& figures) {
    static void* lib = [] { void* l = dlopen("libSDL2-2.0.so.0", RTLD_NOW); return l ? l : dlopen("libSDL2.so", RTLD_NOW); }();
    if (!lib) fail<RuntimeError>("PyToCPP's matplotlib shows windows with SDL2, which is not installed; use savefig(), or: sudo apt install libsdl2-2.0-0");
    const auto get = [&]<class F>(F*& f, const char* name) { f = reinterpret_cast<F*>(dlsym(lib, name)); if (!f) fail<RuntimeError>(std::string("SDL2 has no ") + name); };
    int (*init)(std::uint32_t);
    const char* (*error)();
    void* (*create)(const char*, int, int, int, int, std::uint32_t);
    void (*destroy)(void*);
    std::uint32_t (*id_of)(void*);
    void* (*surface)(void*);
    int (*update)(void*);
    void* (*wrap)(void*, int, int, int, int, std::uint32_t, std::uint32_t, std::uint32_t, std::uint32_t);
    int (*blit)(void*, const void*, void*, void*);
    void (*release)(void*);
    int (*wait)(void*);
    void (*size_of)(void*, int*, int*);
    int (*hint)(const char*, const char*);
    get(init, "SDL_InitSubSystem"), get(error, "SDL_GetError"), get(create, "SDL_CreateWindow"), get(destroy, "SDL_DestroyWindow"), get(id_of, "SDL_GetWindowID"), get(surface, "SDL_GetWindowSurface");
    get(update, "SDL_UpdateWindowSurface"), get(wrap, "SDL_CreateRGBSurfaceFrom"), get(blit, "SDL_UpperBlit"), get(release, "SDL_FreeSurface"), get(wait, "SDL_WaitEvent"), get(size_of, "SDL_GetWindowSize"), get(hint, "SDL_SetHint");
    hint("SDL_NO_SIGNAL_HANDLERS", "1"), hint("SDL_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR", "0");
    constexpr std::uint32_t kVideo = 0x20;
    if (init(kVideo) != 0) fail<RuntimeError>(std::string("PyToCPP's matplotlib cannot open a window: ") + error());
    struct Open { void* window; Figure* figure; double w, h; };
    std::vector<Open> open;
    const auto paint = [&](Open& o) {
      int w, h;
      size_of(o.window, &w, &h);
      o.figure->width = w / o.figure->dpi, o.figure->height = h / o.figure->dpi;
      if (o.figure->always_tight) o.figure->tight();
      Pixels p(w, h, o.figure->dpi);
      o.figure->draw(p);
      Picture all = p.picture();
      void* image = wrap(all.rgba.data(), all.w, all.h, 32, all.w * 4, 0xFFu, 0xFF00u, 0xFF0000u, 0u);
      if (image) blit(image, nullptr, surface(o.window), nullptr), release(image);
      update(o.window);
    };
    constexpr int kCenter = 0x2FFF0000;
    constexpr std::uint32_t kResizable = 0x20;
    for (const auto& f : figures) {
      const std::string name = "Figure " + std::to_string(f->number);
      void* w = create(name.c_str(), kCenter, kCenter, std::max(1, int(f->width * f->dpi)), std::max(1, int(f->height * f->dpi)), kResizable);
      if (!w) fail<RuntimeError>(std::string("PyToCPP's matplotlib cannot open a window: ") + error());
      open.push_back({w, f.get(), f->width, f->height});
      paint(open.back());
    }
    alignas(8) unsigned char event[128];                    // an SDL_Event has 56 bytes
    const auto word = [&](int at) { std::uint32_t v; std::memcpy(&v, event + at, 4); return v; };
    while (!open.empty() && wait(event)) {
      const std::uint32_t type = word(0), id = word(8);
      const auto it = std::find_if(open.begin(), open.end(), [&](const Open& o) { return id_of(o.window) == id; });
      if (type == 0x100) { for (Open& o : open) destroy(o.window); open.clear(); break; }   // SDL_QUIT
      if (it == open.end()) continue;
      const bool closed = (type == 0x200 && event[12] == 14) || (type == 0x300 && word(20) == 'q');   // the close button, or q
      if (closed) destroy(it->window), it->figure->width = it->w, it->figure->height = it->h, open.erase(it);
      else if (type == 0x200 && (event[12] == 3 || event[12] == 6)) paint(*it);   // exposed, size changed
    }
  }
};

// ---- What subplots() gives -----------------------------------------------------------------------------------------
class AxesRow final : public Object {
 public:
  py::List<Ref<Axes>> all = py::List<Ref<Axes>>::make();
  Str py_type_name() override { return "ndarray"; }
  Ref<Axes> __getitem__(const Int& i) const {
    const std::int64_t n = std::int64_t(all.size()), k = i.to_i64();
    if (k < -n || k >= n) fail<IndexError>("index " + std::to_string(k) + " is out of bounds for axis 0 with size " + std::to_string(n));
    return all[i];
  }
  Int __len__() const { return Int(all.size()); }
  Int py_len() override { return __len__(); }
  Iter<Ref<Axes>> __iter__() const { return Iter<Ref<Axes>>(all); }
  Iter<Any> py_iter() override { return Iter<Any>(all); }
  Any py_getitem(const Any& key) override { return Any(__getitem__(key.as_int())); }
  py::List<Ref<Axes>> flat() const { return all; }
  Ref<AxesRow> flatten() const { auto r = make<AxesRow>(); for (const auto& a : all) r->all.append(a); return r; }
  Ref<AxesRow> ravel() const { return flatten(); }
  py::List<Ref<Axes>> tolist() const { return flatten()->all; }
  Int size() const { return __len__(); }
};
class AxesGrid final : public Object {
 public:
  py::List<Ref<AxesRow>> rows = py::List<Ref<AxesRow>>::make();
  Str py_type_name() override { return "ndarray"; }
  Ref<AxesRow> __getitem__(const Int& i) const {
    const std::int64_t n = std::int64_t(rows.size()), k = i.to_i64();
    if (k < -n || k >= n) fail<IndexError>("index " + std::to_string(k) + " is out of bounds for axis 0 with size " + std::to_string(n));
    return rows[i];
  }
  Int __len__() const { return Int(rows.size()); }
  Int py_len() override { return __len__(); }
  Iter<Ref<AxesRow>> __iter__() const { return Iter<Ref<AxesRow>>(rows); }
  Iter<Any> py_iter() override { return Iter<Any>(rows); }
  Any py_getitem(const Any& key) override { return Any(__getitem__(key.as_int())); }
  Ref<AxesRow> flatten() const { auto r = make<AxesRow>(); for (const auto& row : rows) for (const auto& a : row->all) r->all.append(a); return r; }
  Ref<AxesRow> ravel() const { return flatten(); }
  py::List<Ref<Axes>> flat() const { return flatten()->all; }
  Int size() const { return Int(flatten()->all.size()); }
};
inline Ref<AxesRow> row_of(const std::vector<Ref<Axes>>& v, std::size_t from, std::size_t n) { auto r = make<AxesRow>(); for (std::size_t i = from; i < from + n; ++i) r->all.append(v[i]); return r; }
inline Ref<AxesGrid> grid_of(const std::vector<Ref<Axes>>& v, int rows, int cols) { auto g = make<AxesGrid>(); for (int r = 0; r < rows; ++r) g->rows.append(row_of(v, std::size_t(r * cols), std::size_t(cols))); return g; }

class AxisHandle final : public Object {                    // ax.xaxis
 public:
  Ref<Axes> axes;
  char which;
  AxisHandle(Ref<Axes> a, char w) : axes(std::move(a)), which(w) {}
  Str py_type_name() override { return which == 'x' ? "XAxis" : "YAxis"; }
  Axis& axis() const { return axes->axis_of(which); }
  void set_visible(bool v) const { axis().shown = v; }
  void set_inverted(bool v) const { axes->update(), axis().inverted = v; }
  void grid(const KwArg& kw, const Any& on) const { KwArg k = is_none(kw) ? KwArg::make() : kw.copy(); k.set("axis", Any(Str(std::string(1, which)))); axes->grid_({read(on)}, k); }
  void set_major_formatter(const Any& f) const {
    Axis& a = axis();
    if (f.is_str()) { const Str s = f.as_str(); a.format = [s](double v, int i) { return s.to_std().find('{') == std::string::npos ? str(mod(s, Any(v))).to_std() : [&] { KwArg k = KwArg::make(); k.set("x", Any(v)), k.set("pos", Any(Int(i))); return s.format_map(k).to_std(); }(); }; return; }
    a.format = [f](double v, int i) { return str(f.object()->py_call(py::Args::of(v, Int(i)))).to_std(); };
  }
};

class Rc final : public Object {                            // rcParams
 public:
  Str py_type_name() override { return "RcParams"; }
  void __setitem__(const Str& key, const Any& value) const {
    Settings& s = settings();
    const std::string k = key.to_std();
    const Arg v = read(value);
    const auto size = [&](double& to) { to = font_size(v, 10); };
    if (k == "figure.figsize" && v.nums.size() == 2) s.width = v.nums[0], s.height = v.nums[1];
    else if (k == "figure.dpi") s.dpi = v.n;
    else if (k == "savefig.dpi") s.save_dpi = v.text() ? 0 : v.n;
    else if (k == "font.size") s.font = v.n;
    else if (k == "lines.linewidth") s.line = v.n;
    else if (k == "lines.markersize") s.marker = v.n;
    else if (k == "axes.grid") s.grid = v.n != 0;
    else if (k == "grid.alpha") s.grid_alpha = v.n;
    else if (k == "axes.titlesize") size(s.title);
    else if (k == "axes.labelsize") size(s.label);
    else if (k == "xtick.labelsize") size(s.xtick);
    else if (k == "ytick.labelsize") size(s.ytick);
    else if (k == "legend.fontsize") size(s.legend);
    else if (k == "figure.titlesize") size(s.figure_title);
    else if (k == "axes.spines.top") s.top = v.n != 0;
    else if (k == "axes.spines.right") s.right = v.n != 0;
    else if (k == "axes.unicode_minus" || k == "font.family" || k == "font.sans-serif") { if (k == "font.family" && v.text() && v.s != "sans-serif" && v.s != "DejaVu Sans") fail("PyToCPP's matplotlib has only the font DejaVu Sans"); }
    else fail<KeyError>("PyToCPP's matplotlib does not support the setting '" + k + "' in rcParams");
  }
  void py_setitem(const Any& k, const Any& v) override { __setitem__(k.as_str(), v); }
  void set(const Str& k, const Any& v) const { __setitem__(k, v); }
  void update(const Any& d) const { for (Any k : d) __setitem__(k.as_str(), d.object()->py_getitem(k)); }
};
inline const Ref<Rc>& rc() { static const Ref<Rc> r = make<Rc>(); return r; }
class Styles final : public Object {
 public:
  Str py_type_name() override { return "module"; }
  void use(const Str& name) const { if (name != Str("default") && name != Str("classic")) fail<OSError>("PyToCPP's matplotlib has only the style 'default', not '" + name.to_std() + "'"); if (name == Str("classic")) fail<OSError>("PyToCPP's matplotlib has only the style 'default'"); settings() = Settings(); }
};
inline const Ref<Styles>& styles() { static const Ref<Styles> s = make<Styles>(); return s; }

// ---- Methods of Axes and Figure, as free functions: the stub names them with @cpp ---------------------------------------
namespace ax {
#define PYRT_MPL_AX(name, ...)                                                                                      \
  template <class Xs> auto name##_star(const Ref<Axes>& ax, const KwArg& kw, const Xs& xs) {                          \
    Args_ args;                                                                                                       \
    if constexpr (std::same_as<Xs, Args_>) args = xs; else args = items_of(xs);                                       \
    __VA_ARGS__                                                                                                              \
  }                                                                                                                   \
  template <class... A> auto name(const Ref<Axes>& ax, const KwArg& kw, const A&... a) { return name##_star(ax, kw, args_of(a...)); }
#define PYRT_MPL_AXES(X)                                                                                              \
  X(plot, return ax->plot_(args, kw);)                                                                                \
  X(scatter, return ax->scatter_(args, kw);)                                                                          \
  X(bar, return ax->bars_(args, kw, false);)                                                                          \
  X(barh, return ax->bars_(args, kw, true);)                                                                          \
  X(hist, return ax->hist_(args, kw);)                                                                                \
  X(pie, return ax->pie_(args, kw);)                                                                                  \
  X(pie_auto, return ax->pie_auto_(args, kw);)                                                                        \
  X(boxplot, return ax->boxplot_(args, kw);)                                                                          \
  X(errorbar, return ax->errorbar_(args, kw);)                                                                        \
  X(fill_between, return ax->fill_between_(args, kw, false);)                                                         \
  X(fill_betweenx, return ax->fill_between_(args, kw, true);)                                                         \
  X(fill, return ax->fill_(args, kw);)                                                                                \
  X(stackplot, return ax->stackplot_(args, kw);)                                                                      \
  X(step, return ax->step_(args, kw);)                                                                                \
  X(stem, return ax->stem_(args, kw);)                                                                                \
  X(imshow, return ax->imshow_(args, kw);)                                                                            \
  X(pcolormesh, return ax->pcolormesh_(args, kw);)                                                                    \
  X(semilogx, return ax->log_plot(args, kw, true, false);)                                                            \
  X(semilogy, return ax->log_plot(args, kw, false, true);)                                                            \
  X(loglog, return ax->log_plot(args, kw, true, true);)                                                               \
  X(axhline, return ax->span(args, kw, false, false);)                                                                \
  X(axvline, return ax->span(args, kw, true, false);)                                                                 \
  X(axhspan, return ax->span(args, kw, false, true);)                                                                 \
  X(axvspan, return ax->span(args, kw, true, true);)                                                                  \
  X(hlines, return ax->lines_(args, kw, false);)                                                                      \
  X(vlines, return ax->lines_(args, kw, true);)                                                                       \
  X(text, return ax->text_(args, kw);)                                                                                \
  X(annotate, return ax->annotate_(args, kw);)                                                                        \
  X(set_title, return ax->title_(args, kw);)                                                                          \
  X(set_xlabel, return ax->label_('x', args, kw);)                                                                    \
  X(set_ylabel, return ax->label_('y', args, kw);)                                                                    \
  X(set_xlim, ax->limit_('x', args, kw); return ax->limits_of('x');)                                                  \
  X(set_ylim, ax->limit_('y', args, kw); return ax->limits_of('y');)                                                  \
  X(set_xticks, ax->ticks_('x', args, kw);)                                                                           \
  X(set_yticks, ax->ticks_('y', args, kw);)                                                                           \
  X(set_xticklabels, ax->tick_labels_('x', args, kw);)                                                                \
  X(set_yticklabels, ax->tick_labels_('y', args, kw);)                                                                \
  X(set_xscale, ax->scale_('x', args, kw);)                                                                           \
  X(set_yscale, ax->scale_('y', args, kw);)                                                                           \
  X(set_aspect, ax->aspect_(args, kw);)                                                                               \
  X(tick_params, ax->tick_params_(args, kw);)                                                                         \
  X(grid, ax->grid_(args, kw);)                                                                                       \
  X(margins, ax->margins_(args, kw);)                                                                                 \
  X(axis, return ax->axis_(args, kw);)                                                                                \
  X(legend, ax->legend_on(args, kw);)                                                                                 \
  X(set, if (!args.empty()) fail<TypeError>("set() takes only keyword arguments"); ax->set_(kw);)
PYRT_MPL_AXES(PYRT_MPL_AX)
#undef PYRT_MPL_AX
inline Artists bar_label(const Ref<Axes>& ax, const Artists& bars, const Any& labels, const KwArg& kw) { return ax->label_bars(bars, kw, read(labels)); }
inline Tuple<double, double> get_xlim(const Ref<Axes>& ax) { return ax->limits_of('x'); }
inline Tuple<double, double> get_ylim(const Ref<Axes>& ax) { return ax->limits_of('y'); }
inline void invert(const Ref<Axes>& ax, char which) { ax->update(); for (Axes* o : which == 'x' ? ax->same_x : ax->same_y) { Axis& a = o->axis_of(which); a.inverted = !a.inverted; } }
inline void invert_xaxis(const Ref<Axes>& ax) { invert(ax, 'x'); }
inline void invert_yaxis(const Ref<Axes>& ax) { invert(ax, 'y'); }
inline void set_axis_off(const Ref<Axes>& ax) { ax->axis_({Arg::of(std::string("off"))}, KwArg::make()); }
inline void set_axis_on(const Ref<Axes>& ax) { ax->axis_({Arg::of(std::string("on"))}, KwArg::make()); }
inline void set_axisbelow(const Ref<Axes>&, const Any& below) { if (!truthy(below)) fail("PyToCPP's matplotlib always draws the grid behind the lines"); }
inline void set_facecolor(const Ref<Axes>& ax, const Any& c) { ax->face = color_of(read(c)); }
inline void set_visible(const Ref<Axes>& ax, bool v) { ax->visible = v; }
inline void minorticks_on(const Ref<Axes>& ax) { ax->x.minor = ax->y.minor = true; }
inline Ref<Axes> twinx(const Ref<Axes>& ax) { return ax->figure->twin(*ax, 'x'); }
inline void clear(const Ref<Axes>& ax) { ax->clear(); }
inline void remove(const Ref<Axes>& ax) { Ref<Axes> keep = ax; std::erase(ax->figure->axes, ax); if (ax->figure->current == ax.get()) ax->figure->current = nullptr; }
inline Str get_title(const Ref<Axes>& ax) { return ax->titles[1]; }
inline Str get_xlabel(const Ref<Axes>& ax) { return ax->x.label; }
inline Str get_ylabel(const Ref<Axes>& ax) { return ax->y.label; }
inline Ref<Transform> transAxes(const Ref<Axes>&) { return make<Transform>('b'); }
inline Ref<Transform> transData(const Ref<Axes>&) { return make<Transform>('d'); }
inline Ref<AxisHandle> xaxis(const Ref<Axes>& ax) { return make<AxisHandle>(ax, 'x'); }
inline Ref<AxisHandle> yaxis(const Ref<Axes>& ax) { return make<AxisHandle>(ax, 'y'); }
inline Ref<Spines> spines(const Ref<Axes>& ax) { return ax->spines_; }
inline Tuple<Artists, py::List<Str>> get_legend_handles_labels(const Ref<Axes>& ax) {
  Artists a = Artists::make();
  py::List<Str> l = py::List<Str>::make();
  for (const auto& i : ax->artists) if (!i->label.empty() && i->label[0] != '_' && i->kind != Artist::Words) a.append(i), l.append(Str(i->label));
  return {a, l};
}
}  // namespace ax

namespace fig {
#define PYRT_MPL_FIG(name, ...)                                                                                      \
  template <class Xs> auto name##_star(const Ref<Figure>& f, const KwArg& kw, const Xs& xs) {                         \
    Args_ args;                                                                                                       \
    if constexpr (std::same_as<Xs, Args_>) args = xs; else args = items_of(xs);                                       \
    __VA_ARGS__                                                                                                              \
  }                                                                                                                   \
  template <class... A> auto name(const Ref<Figure>& f, const KwArg& kw, const A&... a) { return name##_star(f, kw, args_of(a...)); }
PYRT_MPL_FIG(add_subplot, return f->subplot_(args, kw);)
PYRT_MPL_FIG(subplots, int r, c; return f->grid(args, kw, r, c).front();)
PYRT_MPL_FIG(subplots_row, int r, c; const auto v = f->grid(args, kw, r, c); return row_of(v, 0, v.size());)
PYRT_MPL_FIG(subplots_grid, int r, c; const auto v = f->grid(args, kw, r, c); return grid_of(v, r, c);)
PYRT_MPL_FIG(colorbar, return f->colorbar_(args, kw);)
PYRT_MPL_FIG(suptitle, Call c("suptitle", args, kw, {"t"}); f->title = c.need("t").s; f->title_y = c.num("y", 0.98); text_style(c, f->title_style); c.end();)
PYRT_MPL_FIG(supxlabel, Call c("supxlabel", args, kw, {"t"}); f->x_title = c.need("t").s; text_style(c, f->x_style); c.end();)
PYRT_MPL_FIG(supylabel, Call c("supylabel", args, kw, {"t"}); f->y_title = c.need("t").s; text_style(c, f->y_style); c.end();)
PYRT_MPL_FIG(tight_layout, Call c("tight_layout", args, kw, {}); const double pad = c.num("pad", 1.08), h = c.num("h_pad", -1), w = c.num("w_pad", -1); c.end(); f->tight(pad, h, w);)
PYRT_MPL_FIG(subplots_adjust, Call c("subplots_adjust", args, kw, {"left", "bottom", "right", "top", "wspace", "hspace"});
             f->left = c.num("left", f->left); f->bottom = c.num("bottom", f->bottom); f->right = c.num("right", f->right); f->top = c.num("top", f->top);
             f->wspace = c.num("wspace", f->wspace); f->hspace = c.num("hspace", f->hspace); c.end();
             if (f->left >= f->right) fail("left cannot be >= right"); if (f->bottom >= f->top) fail("bottom cannot be >= top");)
PYRT_MPL_FIG(savefig, Call c("savefig", args, kw, {"fname"}); const Arg n = c.need("fname");
             const std::string path = n.text() ? n.s : !n.obj.is_none() && type_name(n.obj) == Str("PosixPath") ? str(n.obj).to_std() : (fail<TypeError>("PyToCPP's matplotlib saves to a file name, not to a file object"), "");
             f->save_(path, c);)
PYRT_MPL_FIG(text, Ref<Axes> a = f->axes.empty() ? f->subplot_({}, KwArg::make()) : f->axes[0]; auto t = a->text_(args, kw); if (t->across == 0) t->across = 'f'; return t;)
PYRT_MPL_FIG(add_axes, Call c("add_axes", args, kw, {"rect"}); const Arg r = c.need("rect"); c.end(); if (r.nums.size() != 4) fail("add_axes() needs [left, bottom, width, height]");
             auto a = f->add_axes(); a->placed = true; a->place = {r.nums[0], r.nums[1], r.nums[0] + r.nums[2], r.nums[1] + r.nums[3]}; return a;)
inline Ref<Axes> gca(const Ref<Figure>& f) { return f->current ? Ref<Axes>(f->current) : f->subplot_({}, KwArg::make()); }
inline void set_size_inches(const Ref<Figure>& f, double w, double h) { f->width = w, f->height = h; }
inline void set_dpi(const Ref<Figure>& f, double d) { f->dpi = d; }
inline void set_facecolor(const Ref<Figure>& f, const Any& c) { f->face = color_of(read(c)); }
inline py::List<Ref<Axes>> axes(const Ref<Figure>& f) { auto l = py::List<Ref<Axes>>::make(); for (const auto& a : f->axes) l.append(a); return l; }
inline Int number(const Ref<Figure>& f) { return f->number; }
inline void clear(const Ref<Figure>& f) { f->axes.clear(), f->current = nullptr, f->title.clear(), f->x_title.clear(), f->y_title.clear(); }
}  // namespace fig

inline Any none_or(auto f) { if constexpr (std::is_void_v<decltype(f())>) { f(); return Any(); } else return Any(f()); }
}  // namespace py::mpl

namespace py::mpl {
inline KwArg keywords(const py::Args& a) { KwArg k = KwArg::make(); for (const auto& [n, v] : a.kw) k.set(n, v); return k; }
// ax.plot(...) on a value whose type only the running program knows.
inline Any Axes::py_call_method(std::string_view name, const py::Args& args) {
  const Ref<Axes> self(this);
#define PYRT_MPL_CALL(n, ...) if (name == #n) return none_or([&] { return ax::n##_star(self, keywords(args), args.pos); });
  PYRT_MPL_AXES(PYRT_MPL_CALL)
#undef PYRT_MPL_CALL
  return Object::py_call_method(name, args);
}
inline Any Figure::py_call_method(std::string_view name, const py::Args& args) {
  const Ref<Figure> self(this);
#define PYRT_MPL_CALL(n) if (name == #n) return none_or([&] { return fig::n##_star(self, keywords(args), args.pos); });
  PYRT_MPL_CALL(add_subplot) PYRT_MPL_CALL(colorbar) PYRT_MPL_CALL(suptitle) PYRT_MPL_CALL(tight_layout) PYRT_MPL_CALL(savefig)
#undef PYRT_MPL_CALL
  return Object::py_call_method(name, args);
}
}  // namespace py::mpl

namespace py {                                              // axes[0], axes[0, 1], ax.spines["top"]
template <class I> auto index(const Ref<mpl::AxesRow>& r, const I& i) { return r->__getitem__(to_index(i)); }
template <class I> auto index(const Ref<mpl::AxesGrid>& g, const I& i) { return g->__getitem__(to_index(i)); }
template <class A, class B> auto index(const Ref<mpl::AxesGrid>& g, const Tuple<A, B>& i) { return g->__getitem__(to_index(get<0>(i)))->__getitem__(to_index(get<1>(i))); }
template <class S> auto index(const Ref<mpl::Spines>& s, const S& name) { return s->get(str(name).to_std()); }
}  // namespace py

namespace py::matplotlib_pyplot {
using mpl::KwArg, mpl::Args_, mpl::state, mpl::args_of, mpl::items_of;

inline Ref<mpl::Figure> new_figure(int number = 0) {
  auto f = make<mpl::Figure>();
  auto& s = state();
  if (!number) number = s.figures.empty() ? 1 : s.figures.rbegin()->first + 1;
  f->number = number, s.figures[number] = f, s.now = number;
  return f;
}
inline Ref<mpl::Figure> gcf() { auto& s = state(); const auto it = s.figures.find(s.now); return it == s.figures.end() ? new_figure() : it->second; }
inline Ref<mpl::Axes> gca() { return mpl::fig::gca(gcf()); }
inline void sca(const Ref<mpl::Axes>& a) { a->figure->current = a.get(), state().now = a->figure->number; }

#define PYRT_MPL_PLT(name, ...)                                                                                      \
  template <class Xs> auto name##_star(const KwArg& kw, const Xs& xs) {                                               \
    Args_ args;                                                                                                       \
    if constexpr (std::same_as<Xs, Args_>) args = xs; else args = items_of(xs);                                       \
    __VA_ARGS__                                                                                                              \
  }                                                                                                                   \
  template <class... A> auto name(const KwArg& kw, const A&... a) { return name##_star(kw, args_of(a...)); }
#define PYRT_MPL_ON_AX(name, ...) PYRT_MPL_PLT(name, return mpl::ax::name##_star(gca(), kw, args);)
PYRT_MPL_AXES(PYRT_MPL_ON_AX)
#undef PYRT_MPL_ON_AX
PYRT_MPL_PLT(title, return gca()->title_(args, kw);)
PYRT_MPL_PLT(xlabel, return gca()->label_('x', args, kw);)
PYRT_MPL_PLT(ylabel, return gca()->label_('y', args, kw);)
PYRT_MPL_PLT(xlim, auto a = gca(); if (!args.empty() || len(kw) > 0) a->limit_('x', args, kw); return a->limits_of('x');)
PYRT_MPL_PLT(ylim, auto a = gca(); if (!args.empty() || len(kw) > 0) a->limit_('y', args, kw); return a->limits_of('y');)
PYRT_MPL_PLT(xticks, gca()->ticks_('x', args, kw);)
PYRT_MPL_PLT(yticks, gca()->ticks_('y', args, kw);)
PYRT_MPL_PLT(xscale, gca()->scale_('x', args, kw);)
PYRT_MPL_PLT(yscale, gca()->scale_('y', args, kw);)
PYRT_MPL_PLT(figure, mpl::Call c("figure", args, kw, {"num"}); const mpl::Arg n = c.take("num"); if (n.text()) mpl::fail<TypeError>("PyToCPP's matplotlib supports only numbers for figure(), not names");
             auto& s = state(); if (n.number()) if (const auto it = s.figures.find(int(n.n)); it != s.figures.end()) { s.now = int(n.n); return it->second; }
             auto f = new_figure(n.number() ? int(n.n) : 0); f->size(c); c.end(); return f;)
PYRT_MPL_PLT(subplots, auto f = new_figure(); auto a = mpl::fig::subplots_star(f, kw, args); return Tuple<Ref<mpl::Figure>, Ref<mpl::Axes>>(f, a);)
PYRT_MPL_PLT(subplots_row, auto f = new_figure(); auto a = mpl::fig::subplots_row_star(f, kw, args); return Tuple<Ref<mpl::Figure>, Ref<mpl::AxesRow>>(f, a);)
PYRT_MPL_PLT(subplots_grid, auto f = new_figure(); auto a = mpl::fig::subplots_grid_star(f, kw, args); return Tuple<Ref<mpl::Figure>, Ref<mpl::AxesGrid>>(f, a);)
PYRT_MPL_PLT(subplot, return gcf()->subplot_(args, kw);)
PYRT_MPL_PLT(subplot2grid, mpl::Call c("subplot2grid", args, kw, {"shape", "loc", "rowspan", "colspan"}); const mpl::Arg s = c.need("shape"), l = c.need("loc");
             const int rs = int(c.num("rowspan", 1)), cs = int(c.num("colspan", 1)), rows = int(s.nums.at(0)), cols = int(s.nums.at(1)), r = int(l.nums.at(0)), k = int(l.nums.at(1)); c.end();
             if (r < 0 || k < 0 || r + rs > rows || k + cs > cols) mpl::fail<IndexError>("GridSpec slice would result in no space allocated for subplot");
             return gcf()->cell(rows, cols, r * cols + k + 1, (r + rs - 1) * cols + k + cs, KwArg::make());)
PYRT_MPL_PLT(colorbar, return mpl::fig::colorbar_star(gcf(), kw, args);)
PYRT_MPL_PLT(suptitle, mpl::fig::suptitle_star(gcf(), kw, args);)
PYRT_MPL_PLT(tight_layout, mpl::fig::tight_layout_star(gcf(), kw, args);)
PYRT_MPL_PLT(subplots_adjust, mpl::fig::subplots_adjust_star(gcf(), kw, args);)
PYRT_MPL_PLT(savefig, mpl::fig::savefig_star(gcf(), kw, args);)
PYRT_MPL_PLT(figtext, return mpl::fig::text_star(gcf(), kw, args);)
PYRT_MPL_PLT(axes, if (args.empty()) return gcf()->add_axes(); return mpl::fig::add_axes_star(gcf(), kw, args);)
inline mpl::Artists bar_label(const mpl::Artists& bars, const Any& labels, const KwArg& kw) { return mpl::ax::bar_label(gca(), bars, labels, kw); }
inline Ref<mpl::Axes> twinx() { return mpl::ax::twinx(gca()); }
inline void minorticks_on() { mpl::ax::minorticks_on(gca()); }
inline void cla() { gca()->clear(); }
inline void clf() { mpl::fig::clear(gcf()); }
inline py::List<Int> get_fignums() { auto l = py::List<Int>::make(); for (const auto& [n, f] : state().figures) l.append(Int(n)); return l; }
inline void close(const Any& what = Any()) {
  auto& s = state();
  if (what.is_none()) s.figures.erase(s.now);
  else if (what.is_str()) { if (what.as_str() != Str("all")) mpl::fail<TypeError>("PyToCPP's matplotlib supports only close(), close('all'), close(number) and close(figure)"); s.figures.clear(); }
  else if (what.is_int()) s.figures.erase(int(what.as_int().to_i64()));
  else s.figures.erase(cast<Ref<mpl::Figure>>(what)->number);
  s.now = s.figures.empty() ? 0 : s.figures.rbegin()->first;
}
inline void show(const Any& block = Any()) {
  if (!block.is_none() && !truthy(block)) mpl::fail("PyToCPP's matplotlib does not support show(block=False)");
  auto& s = state();
  const char* backend = std::getenv("MPLBACKEND");
  if (s.quiet || (backend && (!strcasecmp(backend, "agg") || !strcasecmp(backend, "svg")))) {
    static bool told = false;
    if (!std::exchange(told, true)) py::out.flush(), std::fputs("UserWarning: FigureCanvasAgg is non-interactive, and thus cannot be shown\n", stderr);
    return;
  }
  std::vector<Ref<mpl::Figure>> all;
  for (const auto& [n, f] : s.figures) all.push_back(f);
  if (all.empty()) return;
  py::out.flush();
  mpl::Window::run(all);
  s.figures.clear(), s.now = 0;
}
inline const Ref<mpl::Rc>& rcParams = mpl::rc();
inline const Ref<mpl::Styles>& style = mpl::styles();
}  // namespace py::matplotlib_pyplot
