// Python's `re` module: a backtracking matcher over code points with the
// semantics of CPython's sre.  Patterns and Matches are used through py::Ref.
// The backtracking state lives on the heap, so long subjects never grow the C++
// stack; recursion happens only for the lexical nesting of the pattern.
#pragma once

#include <map>
#include <memory>

#include "pyrt.hpp"

namespace py::re {

inline const Int NOFLAG = 0, IGNORECASE = 2, MULTILINE = 8, DOTALL = 16, VERBOSE = 64, ASCII = 256, UNICODE = 32;
// Generated code spells `re.I` as I_ (I is a macro in <complex.h>).
inline const Int I_ = 2;
inline const Int I = 2, M = 8, S = 16, X = 64, A = 256, U = 32;

class PatternError : public PYRT_BASE Exception {
 public:
  Str msg;
  Any pattern, pos, lineno, colno;

  PatternError() = default;
  void __init__(const Str& message, const Any& source = None, const Any& at = None) {
    msg = message;
    pattern = source;
    pos = at;
    std::string text = message.to_std();
    if (!source.is_none() && !at.is_none()) {
      const std::string src = source.as_str().to_std();
      std::int64_t line = 1, col = 1, i = 0, p = cast<Int>(at).to_i64();
      for (const char* c = src.data(); c < src.data() + src.size() && i < p; ++i) {
        if (utf8_decode(c) == '\n') ++line, col = 1;
        else ++col;
      }
      lineno = Int(line);
      colno = Int(col);
      text += " at position " + std::to_string(p);
      if (src.find('\n') != src.npos) text += " (line " + std::to_string(line) + ", column " + std::to_string(col) + ")";
    }
    Exception::__init__(Str(text));
  }
  Str py_type_name() override { return "PatternError"; }
  std::string_view py_module() override { return "re"; }
  Any py_getattr(std::string_view name) override {
    if (name == "msg") return msg;
    if (name == "pattern") return pattern;
    if (name == "pos") return pos;
    if (name == "lineno") return lineno;
    if (name == "colno") return colno;
    return Exception::py_getattr(name);
  }
};
using error = PatternError;

namespace detail {

enum : unsigned { kI = 2, kL = 4, kM = 8, kS = 16, kU = 32, kX = 64, kA = 256 };
inline constexpr std::int64_t kInf = std::int64_t{1} << 62;
inline constexpr std::int64_t kMaxRepeat = 4294967295LL;

// ---- Characters ----------------------------------------------------------------------
inline char32_t lower(char32_t c, bool ascii) {
  if (c < 128) return c >= 'A' && c <= 'Z' ? c + 32 : c;
  if (ascii) return c;
  std::string out;
  unicode::append_lower(out, c);
  const char* p = out.data();
  return utf8_decode(p);
}
inline char32_t upper(char32_t c, bool ascii) {
  if (c < 128) return c >= 'a' && c <= 'z' ? c - 32 : c;
  if (ascii) return c;
  std::string out;
  unicode::append_upper(out, c);
  const char* p = out.data();
  const char32_t u = utf8_decode(p);
  return p == out.data() + out.size() ? u : c;
}
// Characters that are equal when case is ignored have one fold.
inline char32_t fold(char32_t c, bool ascii) {
  c = lower(c, ascii);
  if (ascii || c < 128) return c;
  switch (c) {
    case 0x131: return 'i';
    case 0x17F: return 's';
    case 0xB5: return 0x3BC;
    case 0x3C2: return 0x3C3;
    case 0x3D0: return 0x3B2;
    case 0x3D1: return 0x3B8;
    case 0x3D5: return 0x3C6;
    case 0x3D6: return 0x3C0;
    case 0x3F0: return 0x3BA;
    case 0x3F1: return 0x3C1;
    case 0x3F5: return 0x3B5;
    case 0x345: case 0x1FBE: return 0x3B9;
    case 0x1E9B: return 0x1E61;
    default: return c;
  }
}
inline bool is_digit(char32_t c, bool ascii) {
  if (c < 128) return c >= '0' && c <= '9';
  return !ascii && (unicode::properties(c) & unicode::kNumberMask) == unicode::kDecimal;
}
inline bool is_space(char32_t c, bool ascii) {
  if (c < 128) return c == ' ' || (c >= 9 && c <= 13) || (!ascii && c >= 28 && c <= 31);
  return !ascii && (unicode::properties(c) & unicode::kSpace) != 0;
}
inline bool is_word(char32_t c, bool ascii) {
  if (c < 128) return c == '_' || (c >= '0' && c <= '9') || ((c | 32) >= 'a' && (c | 32) <= 'z');
  return !ascii && (unicode::properties(c) & (unicode::kAlpha | unicode::kNumberMask)) != 0;
}

enum : unsigned { cD = 1, cND = 2, cS = 4, cNS = 8, cW = 16, cNW = 32 };

// One character's worth of pattern: a literal, a dot or a set.
struct Item {
  enum Kind { Lit, Dot, Set } kind = Lit;
  unsigned flags = 0;
  char32_t ch = 0;
  bool negate = false;
  unsigned categories = 0;
  std::vector<std::pair<char32_t, char32_t>> ranges;

  bool in_ranges(char32_t c) const {
    for (const auto& [lo, hi] : ranges)
      if (c >= lo && c <= hi) return true;
    return false;
  }
  bool matches(char32_t c) const {
    const bool ascii = flags & kA;
    if (kind == Lit) return c == ch || ((flags & kI) && fold(c, ascii) == fold(ch, ascii));
    if (kind == Dot) return (flags & kS) || c != '\n';
    bool in = in_ranges(c);
    if (!in && (flags & kI)) {
      const char32_t f = fold(c, ascii);
      in = in_ranges(f) || in_ranges(lower(c, ascii)) || in_ranges(upper(c, ascii)) || in_ranges(upper(f, ascii));
      if (!in && !ascii) {
        static constexpr char32_t extra[] = {0x131, 0x130, 0x17F, 0x212A, 0x212B, 0xB5, 0x3BC, 0x3C2, 0x3D0, 0x3D1,
                                             0x3D5, 0x3D6, 0x3F0, 0x3F1, 0x3F5, 0x345, 0x1FBE, 0x1E9B};
        for (char32_t e : extra)
          if (fold(e, false) == f && in_ranges(e)) in = true;
      }
    }
    if (!in && categories) {
      if (categories & (cD | cND)) {
        const bool d = is_digit(c, ascii);
        in = ((categories & cD) && d) || ((categories & cND) && !d);
      }
      if (!in && (categories & (cS | cNS))) {
        const bool s = is_space(c, ascii);
        in = ((categories & cS) && s) || ((categories & cNS) && !s);
      }
      if (!in && (categories & (cW | cNW))) {
        const bool w = is_word(c, ascii);
        in = ((categories & cW) && w) || ((categories & cNW) && !w);
      }
    }
    return in != negate;
  }
};

// ---- Parse tree ----------------------------------------------------------------------
struct Node {
  enum Kind { One, At, Seq, Alt, Group, Repeat, Look, Atomic, Backref, Cond };
  Kind kind = Seq;
  unsigned flags = 0;
  int item = -1;                  // One
  int at = 0;                     // At: ^ $ A Z b B
  int group = -1;                 // Group (-1: non-capturing), Backref, Cond
  std::int64_t min = 0, max = 0;  // Repeat
  int mode = 0;                   // Repeat: 0 greedy, 1 lazy, 2 possessive
  bool behind = false, negate = false;
  std::int64_t width = 0;         // Look behind
  std::vector<std::unique_ptr<Node>> kids;
};
using NodeP = std::unique_ptr<Node>;

struct Inst {
  enum Op { One, Rep, At, Split, Jmp, Save, Backref, RepInit, Until, Look, Atomic, Cond, Ok };
  Op op = Ok;
  unsigned flags = 0;
  int a = 0;           // item, slot, group, counter, at-kind
  int x = 0, y = 0;    // jump targets
  std::int64_t min = 0, max = 0, width = 0;
  int mode = 0;
  bool behind = false, negate = false;
};

struct Program {
  std::vector<Inst> code;
  std::vector<Item> items;
  int groups = 0, counters = 0;
  unsigned flags = 0;
  std::vector<std::pair<std::string, int>> names;
  int group_of(std::string_view name) const {
    for (const auto& [n, g] : names)
      if (n == name) return g;
    return -1;
  }
};

inline std::u32string decode(std::string_view s) {
  std::u32string out;
  out.reserve(s.size());
  for (const char *p = s.data(), *end = p + s.size(); p < end;) out += utf8_decode(p);
  return out;
}
inline std::string encode(std::u32string_view s) {
  std::string out;
  for (char32_t c : s) utf8_append(out, c);
  return out;
}
inline std::string repr_of(std::u32string_view s) { return Str(encode(s)).quoted().to_std(); }
inline bool ascii_letter(char32_t c) { return c < 128 && (c | 32) >= 'a' && (c | 32) <= 'z'; }
inline bool digit09(char32_t c) { return c >= '0' && c <= '9'; }
inline bool octal(char32_t c) { return c >= '0' && c <= '7'; }
inline int hex_value(char32_t c) {
  if (digit09(c)) return c - '0';
  if (c < 128 && (c | 32) >= 'a' && (c | 32) <= 'f') return (c | 32) - 'a' + 10;
  return -1;
}
inline bool is_identifier(std::u32string_view name) { return !name.empty() && Str(encode(name)).isidentifier(); }

class Parser {
 public:
  Parser(const Str& source, unsigned flags, Program& program)
      : source_(source), src_(decode(source.view())), flags_(flags), prog_(program) {}

  [[gnu::cold]] NodeP parse() {
    NodeP root = alternation(0);
    if (i_ < src_.size()) fail("unbalanced parenthesis", i_);
    if (!(flags_ & kA)) flags_ |= kU;
    else if (flags_ & kU) throw_error<ValueError>("ASCII and UNICODE flags are incompatible");
    prog_.flags = flags_;
    prog_.groups = static_cast<int>(closed_.size());
    for (const auto& [g, at] : conditions_)
      if (g > prog_.groups) fail("invalid group reference " + std::to_string(g), at);
    return root;
  }

 private:
  [[noreturn]] void fail(const std::string& message, std::size_t at) const {
    throw_new<PatternError>(Str(message), Any(source_), Any(Int(static_cast<std::int64_t>(at))));
  }
  [[gnu::cold]] bool more() const { return i_ < src_.size(); }
  [[gnu::cold]] char32_t peek(std::size_t k = 0) const { return i_ + k < src_.size() ? src_[i_ + k] : 0; }
  [[gnu::cold]] bool eat(char32_t c) {
    if (more() && src_[i_] == c) return ++i_, true;
    return false;
  }
  [[gnu::cold]] NodeP node(Node::Kind kind) const {
    NodeP n = std::make_unique<Node>();
    n->kind = kind;
    n->flags = flags_;
    return n;
  }
  [[gnu::cold]] NodeP one(Item item) {
    item.flags = flags_;
    NodeP n = node(Node::One);
    n->item = static_cast<int>(prog_.items.size());
    prog_.items.push_back(std::move(item));
    return n;
  }
  [[gnu::cold]] NodeP literal(char32_t c) {
    Item item;
    item.ch = c;
    return one(std::move(item));
  }
  [[gnu::cold]] NodeP category(unsigned cat) {
    Item item;
    item.kind = Item::Set;
    item.categories = cat;
    return one(std::move(item));
  }
  [[gnu::cold]] NodeP anchor(int kind) {
    NodeP n = node(Node::At);
    n->at = kind;
    return n;
  }

  [[gnu::cold]] NodeP alternation(int depth) {
    if (depth > 500) fail("pattern nested too deeply", i_);
    NodeP first = sequence(depth, true);
    if (!(more() && peek() == '|')) return first;
    NodeP alt = node(Node::Alt);
    alt->kids.push_back(std::move(first));
    while (eat('|')) alt->kids.push_back(sequence(depth, false));
    return alt;
  }

  [[gnu::cold]] NodeP sequence(int depth, bool first) {
    NodeP seq = node(Node::Seq);
    while (more() && peek() != '|' && peek() != ')') {
      const std::size_t here = i_;
      const char32_t c = src_[i_++];
      if (flags_ & kX) {
        if (c == ' ' || (c >= 9 && c <= 13)) continue;
        if (c == '#') {
          while (more() && src_[i_++] != '\n') {}
          continue;
        }
      }
      auto& out = seq->kids;
      if (c == '\\') out.push_back(escape(here));
      else if (c == '[') out.push_back(set(here));
      else if (c == '.') {
        Item item;
        item.kind = Item::Dot;
        out.push_back(one(std::move(item)));
      } else if (c == '^') out.push_back(anchor('^'));
      else if (c == '$') out.push_back(anchor('$'));
      else if (c == '*' || c == '+' || c == '?' || c == '{') repeat(*seq, c, here);
      else if (c == '(') {
        NodeP g = group(here, depth, first && depth == 0 && seq->kids.empty());
        if (g) out.push_back(std::move(g));
      } else out.push_back(literal(c));
    }
    return seq;
  }

  [[gnu::cold]] bool number(std::int64_t& out) {
    if (!digit09(peek())) return false;
    out = 0;
    while (digit09(peek())) {
      out = out * 10 + (src_[i_++] - '0');
      if (out >= kMaxRepeat) throw_error<OverflowError>("the repetition number is too large");
    }
    return true;
  }

  [[gnu::cold]] void repeat(Node& seq, char32_t c, std::size_t here) {
    std::int64_t min = 0, max = kInf;
    if (c == '?') max = 1;
    else if (c == '+') min = 1;
    else if (c == '{') {
      if (peek() == '}') return seq.kids.push_back(literal(c));
      std::int64_t lo = 0, hi = 0;
      const bool has_lo = number(lo);
      bool has_hi = false, comma = eat(',');
      if (comma) has_hi = number(hi);
      if (!eat('}') || (!has_lo && !comma)) {
        i_ = here + 1;
        return seq.kids.push_back(literal(c));
      }
      min = has_lo ? lo : 0;
      max = !comma ? min : has_hi ? hi : kInf;
      if (max < min) fail("min repeat greater than max repeat", here + 1);
    }
    if (seq.kids.empty() || seq.kids.back()->kind == Node::At) fail("nothing to repeat", here);
    if (seq.kids.back()->kind == Node::Repeat) fail("multiple repeat", here);
    NodeP r = node(Node::Repeat);
    r->min = min;
    r->max = max;
    r->mode = eat('?') ? 1 : eat('+') ? 2 : 0;
    r->kids.push_back(std::move(seq.kids.back()));
    seq.kids.back() = std::move(r);
  }

  // A character code after \x, \u or \U.
  [[gnu::cold]] char32_t hex_escape(std::size_t here, int digits) {
    std::uint32_t v = 0;
    int n = 0;
    for (; n < digits && hex_value(peek()) >= 0; ++n) v = v * 16 + hex_value(src_[i_++]);
    const std::string text = encode(std::u32string_view(src_).substr(here, i_ - here));
    if (n != digits) fail("incomplete escape " + text, here);
    if (v > 0x10FFFF) fail("bad escape " + text, here);
    return v;
  }
  // Escapes meaning one character, inside and outside sets; -1 if `c` is not one.
  [[gnu::cold]] std::int64_t char_escape(char32_t c, std::size_t here) {
    switch (c) {
      case 'a': return 7;
      case 'f': return 12;
      case 'n': return 10;
      case 'r': return 13;
      case 't': return 9;
      case 'v': return 11;
      case '\\': return '\\';
      case 'x': return hex_escape(here, 2);
      case 'u': return hex_escape(here, 4);
      case 'U': return hex_escape(here, 8);
      case 'N':
        if (!eat('{')) fail("missing {", i_);
        fail("\\N{...} escapes are not supported", here);
      default: return -1;
    }
  }
  [[gnu::cold]] static unsigned category_of(char32_t c) {
    switch (c) {
      case 'd': return cD;
      case 'D': return cND;
      case 's': return cS;
      case 'S': return cNS;
      case 'w': return cW;
      case 'W': return cNW;
      default: return 0;
    }
  }
  [[gnu::cold]] char32_t octal_value(std::uint32_t v, std::size_t here) {
    if (v > 0377)
      fail("octal escape value " + encode(std::u32string_view(src_).substr(here, i_ - here)) + " outside of range 0-0o377", here);
    return v;
  }

  [[gnu::cold]] NodeP escape(std::size_t here) {
    if (!more()) fail("bad escape (end of pattern)", here);
    const char32_t c = src_[i_++];
    if (c == 'A' || c == 'Z' || c == 'b' || c == 'B') return anchor(static_cast<int>(c));
    if (const unsigned cat = category_of(c)) return category(cat);
    if (const std::int64_t v = char_escape(c, here); v >= 0) return literal(static_cast<char32_t>(v));
    if (c == '0') {
      std::uint32_t v = 0;
      for (int n = 0; n < 2 && octal(peek()); ++n) v = v * 8 + (src_[i_++] - '0');
      return literal(v);
    }
    if (digit09(c)) {
      int g = c - '0';
      if (digit09(peek())) {
        const char32_t d = src_[i_++];
        if (octal(c) && octal(d) && octal(peek())) {
          const std::uint32_t v = (c - '0') * 64 + (d - '0') * 8 + (src_[i_++] - '0');
          return literal(octal_value(v, here));
        }
        g = g * 10 + (d - '0');
      }
      if (g > static_cast<int>(closed_.size())) fail("invalid group reference " + std::to_string(g), here + 1);
      return backref(g, here);
    }
    if (ascii_letter(c)) fail("bad escape \\" + std::string(1, static_cast<char>(c)), here);
    return literal(c);
  }

  [[gnu::cold]] NodeP backref(int g, std::size_t here) {
    if (!closed_[g - 1]) fail("cannot refer to an open group", here);
    if (behind_first_ >= 0 && g > behind_first_) fail("cannot refer to group defined in the same lookbehind subpattern", i_);
    NodeP n = node(Node::Backref);
    n->group = g;
    return n;
  }

  // One member of a set: a character (>= 0) or a category (cat).
  [[gnu::cold]] std::int64_t set_member(std::size_t open, unsigned& cat) {
    const std::size_t here = i_;
    const char32_t c = src_[i_++];
    cat = 0;
    if (c != '\\') return c;
    if (!more()) fail("unterminated character set", open);
    const char32_t e = src_[i_++];
    if ((cat = category_of(e))) return 0;
    if (e == 'b') return 8;
    if (const std::int64_t v = char_escape(e, here); v >= 0) return v;
    if (octal(e)) {
      std::uint32_t v = e - '0';
      for (int n = 0; n < 2 && octal(peek()); ++n) v = v * 8 + (src_[i_++] - '0');
      return octal_value(v, here);
    }
    if (ascii_letter(e) || digit09(e)) fail("bad escape \\" + encode(std::u32string(1, e)), here);
    return e;
  }

  [[gnu::cold]] NodeP set(std::size_t open) {
    Item item;
    item.kind = Item::Set;
    item.negate = eat('^');
    for (bool first = true;; first = false) {
      if (!more()) fail("unterminated character set", open);
      if (!first && eat(']')) break;
      const std::size_t here = i_;
      unsigned cat = 0, cat2 = 0;
      const std::int64_t lo = set_member(open, cat);
      const std::size_t lo_end = i_;
      if (eat('-')) {
        if (!more()) fail("unterminated character set", open);
        if (peek() == ']') {
          add(item, lo, cat);
          add(item, '-', 0);
          continue;
        }
        const std::int64_t hi = set_member(open, cat2);
        if (cat || cat2 || hi < lo) {
          fail("bad character range " + encode(std::u32string_view(src_).substr(here, lo_end - here)) + "-" +
                   encode(std::u32string_view(src_).substr(lo_end + 1, i_ - lo_end - 1)),
               here);
        }
        item.ranges.emplace_back(static_cast<char32_t>(lo), static_cast<char32_t>(hi));
      } else {
        add(item, lo, cat);
      }
    }
    return one(std::move(item));
  }
  [[gnu::cold]] static void add(Item& item, std::int64_t c, unsigned cat) {
    if (cat) item.categories |= cat;
    else item.ranges.emplace_back(static_cast<char32_t>(c), static_cast<char32_t>(c));
  }

  [[gnu::cold]] std::u32string name_until(char32_t end) {
    const std::size_t start = i_;
    while (more() && peek() != end) ++i_;
    const std::u32string name = src_.substr(start, i_ - start);
    if (!more()) {
      if (name.empty()) fail("missing group name", start);
      fail(std::string("missing ") + static_cast<char>(end) + ", unterminated name", start);
    }
    ++i_;
    if (name.empty()) fail("missing group name", i_ - 1);
    return name;
  }
  [[gnu::cold]] void check_name(const std::u32string& name, std::size_t at) {
    if (!is_identifier(name)) fail("bad character in group name " + repr_of(name), at);
  }

  [[gnu::cold]] void close(std::size_t open) {
    if (!eat(')')) fail("missing ), unterminated subpattern", open);
  }
  [[gnu::cold]] NodeP wrap(Node::Kind kind, std::size_t open, int depth) {
    NodeP n = node(kind);
    n->kids.push_back(alternation(depth + 1));
    close(open);
    return n;
  }
  [[gnu::cold]] NodeP capture(const std::u32string* name, std::size_t name_at, std::size_t open, int depth) {
    const int g = static_cast<int>(closed_.size()) + 1;
    if (g > 1000) fail("too many groups", open);
    if (name) {
      const std::string utf8 = encode(*name);
      if (const int old = prog_.group_of(utf8); old >= 0)
        fail("redefinition of group name " + repr_of(*name) + " as group " + std::to_string(g) + "; was group " + std::to_string(old), name_at);
      prog_.names.emplace_back(utf8, g);
    }
    closed_.push_back(false);
    NodeP n = node(Node::Group);
    n->group = g;
    n->kids.push_back(alternation(depth + 1));
    close(open);
    closed_[g - 1] = true;
    return n;
  }

  [[gnu::cold]] static unsigned flag_of(char32_t c) {
    switch (c) {
      case 'i': return kI;
      case 'L': return kL;
      case 'm': return kM;
      case 's': return kS;
      case 'x': return kX;
      case 'a': return kA;
      case 'u': return kU;
      default: return 0;
    }
  }

  // After "(".  Null when it adds nothing (comment, global flags).
  [[gnu::cold]] NodeP group(std::size_t open, int depth, bool at_start) {
    if (!eat('?')) return capture(nullptr, 0, open, depth);
    if (!more()) fail("unexpected end of pattern", i_);
    const char32_t c = src_[i_++];
    if (c == ':') return wrap(Node::Seq, open, depth);
    if (c == '>') return wrap(Node::Atomic, open, depth);
    if (c == '=' || c == '!') {
      NodeP n = wrap(Node::Look, open, depth);
      n->negate = c == '!';
      return n;
    }
    if (c == '#') {
      while (more() && peek() != ')') ++i_;
      if (!eat(')')) fail("missing ), unterminated comment", open);
      return nullptr;
    }
    if (c == '<') {
      if (!more()) fail("unexpected end of pattern", i_);
      const char32_t d = src_[i_++];
      if (d != '=' && d != '!') fail("unknown extension ?<" + encode(std::u32string(1, d)), open + 1);
      const int saved = behind_first_;
      if (behind_first_ < 0) behind_first_ = static_cast<int>(closed_.size());
      NodeP n = wrap(Node::Look, open, depth);
      behind_first_ = saved;
      n->behind = true;
      n->negate = d == '!';
      return n;
    }
    if (c == 'P') {
      if (eat('<')) {
        const std::size_t at = i_;
        const std::u32string name = name_until('>');
        check_name(name, at);
        return capture(&name, at, open, depth);
      }
      if (eat('=')) {
        const std::size_t at = i_;
        const std::u32string name = name_until(')');
        check_name(name, at);
        const int g = prog_.group_of(encode(name));
        if (g < 0) fail("unknown group name " + repr_of(name), at);
        return backref(g, at);
      }
      if (!more()) fail("unexpected end of pattern", i_);
      fail("unknown extension ?P" + encode(std::u32string(1, peek())), open + 1);
    }
    if (c == '(') {
      const std::size_t at = i_;
      const std::u32string name = name_until(')');
      int g = 0;
      if (is_identifier(name)) {
        g = prog_.group_of(encode(name));
        if (g < 0) fail("unknown group name " + repr_of(name), at);
      } else {
        for (char32_t d : name) {
          if (!digit09(d) || g > 100000) fail("bad character in group name " + repr_of(name), at);
          g = g * 10 + (d - '0');
        }
        if (g == 0) fail("bad group number", at);
        conditions_.emplace_back(g, at);
      }
      NodeP n = node(Node::Cond);
      n->group = g;
      n->kids.push_back(sequence(depth + 1, false));
      if (eat('|')) {
        n->kids.push_back(sequence(depth + 1, false));
        if (more() && peek() == '|') fail("conditional backref with more than two branches", i_);
      }
      close(open);
      return n;
    }
    if (flag_of(c) || c == '-') {
      --i_;
      unsigned on = 0, off = 0;
      while (flag_of(peek())) {
        const unsigned f = flag_of(src_[i_++]);
        if (f == kL) fail("bad inline flags: cannot use 'L' flag with a str pattern", i_);
        on |= f;
        if ((on & (kA | kU)) == (kA | kU)) fail("bad inline flags: flags 'a', 'u' and 'L' are incompatible", i_);
      }
      if (on && eat(')')) {
        if (!at_start) fail("global flags not at the start of the expression", open);
        flags_ |= on;
        return nullptr;
      }
      if (eat('-')) {
        if (!flag_of(peek())) fail(ascii_letter(peek()) ? "unknown flag" : "missing flag", i_);
        while (flag_of(peek())) {
          const unsigned f = flag_of(src_[i_++]);
          if (f & (kA | kU | kL)) fail("bad inline flags: cannot turn off flags 'a', 'u' and 'L'", i_);
          off |= f;
        }
        if (!more() || peek() != ':') fail(ascii_letter(peek()) ? "unknown flag" : "missing :", i_);
      }
      if (!eat(':')) fail(ascii_letter(peek()) ? "unknown flag" : on && !off ? "missing -, : or )" : "missing :", i_);
      if (on & off) fail("bad inline flags: flag turned on and off", i_ - 1);
      const unsigned saved = flags_;
      flags_ = (flags_ | on) & ~off;
      NodeP n = wrap(Node::Seq, open, depth);
      flags_ = saved;
      return n;
    }
    fail("unknown extension ?" + encode(std::u32string(1, c)), open + 1);
  }

  Str source_;
  std::u32string src_;
  unsigned flags_;
  Program& prog_;
  std::size_t i_ = 0;
  std::vector<bool> closed_;
  std::vector<std::pair<int, std::size_t>> conditions_;
  int behind_first_ = -1;  // groups defined before the outermost lookbehind
};

// ---- Compiler ------------------------------------------------------------------------
class Compiler {
 public:
  Compiler(Program& program, const Str& source) : p_(program), source_(source), widths_(program.groups + 1, -1) {}

  [[gnu::cold]] void run(Node& root) {
    emit(root);
    add(Inst::Ok);
  }

 private:
  // The fixed number of characters `n` matches, or -1.
  [[gnu::cold]] std::int64_t width(const Node& n) {
    switch (n.kind) {
      case Node::One: return 1;
      case Node::At: case Node::Look: return 0;
      case Node::Seq: case Node::Group: case Node::Atomic: {
        std::int64_t total = 0;
        for (const NodeP& k : n.kids) {
          const std::int64_t w = width(*k);
          if (w < 0 || (total += w) > kMaxRepeat) return -1;
        }
        return total;
      }
      case Node::Alt: case Node::Cond: {
        const std::int64_t w = width(*n.kids[0]);
        for (const NodeP& k : n.kids)
          if (width(*k) != w) return -1;
        return n.kind == Node::Cond && n.kids.size() == 1 && w != 0 ? -1 : w;
      }
      case Node::Repeat: {
        const std::int64_t w = width(*n.kids[0]);
        if (w < 0 || n.min != n.max || (w && n.min > kMaxRepeat / w)) return -1;
        return w * n.min;
      }
      case Node::Backref: return widths_[n.group];
    }
    return -1;
  }

  [[gnu::cold]] int here() const { return static_cast<int>(p_.code.size()); }
  [[gnu::cold]] int add(Inst::Op op, unsigned flags = 0, int a = 0) {
    Inst in;
    in.op = op;
    in.flags = flags;
    in.a = a;
    p_.code.push_back(in);
    return here() - 1;
  }
  // The single item `n` amounts to, or -1.
  [[gnu::cold]] static int single(const Node& n) {
    if (n.kind == Node::One) return n.item;
    if (n.kind == Node::Seq && n.kids.size() == 1) return single(*n.kids[0]);
    return -1;
  }

  [[gnu::cold]] void emit(Node& n) {
    switch (n.kind) {
      case Node::One: add(Inst::One, n.flags, n.item); break;
      case Node::At: add(Inst::At, n.flags, n.at); break;
      case Node::Seq:
        for (NodeP& k : n.kids) emit(*k);
        break;
      case Node::Alt: {
        std::vector<int> ends;
        for (std::size_t i = 0; i < n.kids.size(); ++i) {
          if (i + 1 == n.kids.size()) {
            emit(*n.kids[i]);
          } else {
            const int split = add(Inst::Split);
            p_.code[split].x = here();
            emit(*n.kids[i]);
            ends.push_back(add(Inst::Jmp));
            p_.code[split].y = here();
          }
        }
        for (int e : ends) p_.code[e].x = here();
        break;
      }
      case Node::Group:
        add(Inst::Save, 0, 2 * n.group - 2);
        emit(*n.kids[0]);
        add(Inst::Save, 0, 2 * n.group - 1);
        widths_[n.group] = width(*n.kids[0]);
        break;
      case Node::Repeat: repeat(n); break;
      case Node::Atomic: {
        const int at = add(Inst::Atomic);
        emit(*n.kids[0]);
        add(Inst::Ok, 0, 1);
        p_.code[at].x = here();
        break;
      }
      case Node::Look: {
        const int at = add(Inst::Look);
        p_.code[at].negate = n.negate;
        p_.code[at].behind = n.behind;
        emit(*n.kids[0]);
        add(Inst::Ok, 0, 1);
        p_.code[at].x = here();
        if (n.behind) {
          const std::int64_t w = width(*n.kids[0]);
          if (w < 0) throw_new<PatternError>(Str("look-behind requires fixed-width pattern"));
          p_.code[at].width = w;
        }
        break;
      }
      case Node::Backref: add(Inst::Backref, n.flags, n.group); break;
      case Node::Cond: {
        const int at = add(Inst::Cond, 0, n.group);
        emit(*n.kids[0]);
        const int jmp = add(Inst::Jmp);
        p_.code[at].x = here();
        if (n.kids.size() > 1) emit(*n.kids[1]);
        p_.code[jmp].x = here();
        break;
      }
    }
  }

  [[gnu::cold]] void repeat(Node& n) {
    if (const int item = single(*n.kids[0]); item >= 0) {
      const int at = add(Inst::Rep, n.flags, item);
      p_.code[at].min = n.min;
      p_.code[at].max = n.max;
      p_.code[at].mode = n.mode;
      return;
    }
    const int atomic = n.mode == 2 ? add(Inst::Atomic) : -1;
    const int counter = p_.counters++;
    const int init = add(Inst::RepInit, 0, counter);
    const int body = here();
    emit(*n.kids[0]);
    const int until = add(Inst::Until, 0, counter);
    p_.code[init].x = until;
    p_.code[until].x = body;
    p_.code[until].min = n.min;
    p_.code[until].max = n.max;
    p_.code[until].mode = n.mode == 1;
    if (atomic >= 0) {
      add(Inst::Ok, 0, 1);
      p_.code[atomic].x = here();
    }
  }

  Program& p_;
  Str source_;
  std::vector<std::int64_t> widths_;
};

// ---- Matching ------------------------------------------------------------------------
struct Subject {
  Str str;
  std::u32string text;
};
using SubjectP = std::shared_ptr<const Subject>;

// The last subject is kept: matching at successive positions of one long string
// then decodes it once.
inline SubjectP subject(const Str& s) {
  if (s.is_none()) throw_type_error("expected string or bytes-like object, got 'NoneType'");
  static SubjectP last;
  if (!last || last->str.get() != s.get()) last = std::make_shared<const Subject>(Subject{s, decode(s.view())});
  return last;
}

class Matcher {
 public:
  std::vector<std::int64_t> slots;  // start, end of groups 1...; -1: unset
  int lastindex = -1;
  std::int64_t match_end = 0;
  bool full = false, must_advance = false;

  Matcher(const Program& program, const std::u32string& text, std::int64_t end) : p_(program), s_(text.data()), end_(end) {}

  bool at(std::int64_t start) {
    slots.assign(2 * static_cast<std::size_t>(p_.groups), -1);
    counters_.assign(static_cast<std::size_t>(p_.counters), {0, -1});
    lastindex = -1;
    start_ = start;
    stack_.clear();
    return run(0, start);
  }

 private:
  enum Kind { Choice, Slot, Last, Counter, Greedy, Lazy };
  struct Frame {
    Kind kind;
    int pc;
    std::int64_t a, b;
  };
  struct Count {
    std::int64_t count, last;
  };

  void push(Kind kind, int pc, std::int64_t a, std::int64_t b = 0) {
    if (stack_.size() > 40'000'000) throw_error<MemoryError>("regular expression backtracking stack is too large");
    stack_.push_back({kind, pc, a, b});
  }
  void save_counter(int r) { push(Counter, r, counters_[r].count, counters_[r].last); }
  void restore(const Frame& f) {
    if (f.kind == Slot) slots[f.pc] = f.a;
    else if (f.kind == Last) lastindex = f.pc;
    else if (f.kind == Counter) counters_[f.pc] = {f.a, f.b};
  }
  void unwind(std::size_t base) {
    while (stack_.size() > base) {
      restore(stack_.back());
      stack_.pop_back();
    }
  }
  // Forget the choices above `base` but keep what restores the captures.
  void commit(std::size_t base) {
    std::size_t out = base;
    for (std::size_t i = base; i < stack_.size(); ++i)
      if (stack_[i].kind == Slot || stack_[i].kind == Last || stack_[i].kind == Counter) stack_[out++] = stack_[i];
    stack_.resize(out);
  }

  bool word_at(std::int64_t i, bool ascii) const { return is_word(s_[i], ascii); }
  bool at_position(int kind, unsigned flags, std::int64_t pos) const {
    switch (kind) {
      case '^': return pos == 0 || ((flags & kM) && s_[pos - 1] == '\n');
      case '$':
        if (flags & kM) return pos == end_ || s_[pos] == '\n';
        return pos == end_ || (pos == end_ - 1 && s_[pos] == '\n');
      case 'A': return pos == 0;
      case 'Z': return pos == end_;
      default: {
        if (end_ == 0) return false;
        const bool ascii = flags & kA;
        const bool before = pos > 0 && word_at(pos - 1, ascii);
        const bool after = pos < end_ && word_at(pos, ascii);
        return (before != after) == (kind == 'b');
      }
    }
  }

  // Runs from `pc` until an Ok; on failure the stack is back where it was.
  bool run(int pc, std::int64_t pos) {
    const std::size_t base = stack_.size();
    for (;;) {
      const Inst& in = p_.code[pc];
      switch (in.op) {
        case Inst::One:
          if (pos < end_ && p_.items[in.a].matches(s_[pos])) {
            ++pos, ++pc;
            continue;
          }
          break;
        case Inst::Rep: {
          const Item& item = p_.items[in.a];
          const std::int64_t want = in.mode == 1 ? in.min : in.max;
          std::int64_t n = 0;
          while (n < want && pos + n < end_ && item.matches(s_[pos + n])) ++n;
          if (n < in.min) break;
          if (in.mode == 0 && n > in.min) push(Greedy, pc, pos + in.min, pos + n);
          if (in.mode == 1 && n < in.max) push(Lazy, pc, pos + n, n);
          pos += n, ++pc;
          continue;
        }
        case Inst::At:
          if (at_position(in.a, in.flags, pos)) {
            ++pc;
            continue;
          }
          break;
        case Inst::Split:
          push(Choice, in.y, pos);
          pc = in.x;
          continue;
        case Inst::Jmp: pc = in.x; continue;
        case Inst::Save:
          push(Slot, in.a, slots[in.a]);
          slots[in.a] = pos;
          if (in.a & 1) {
            push(Last, lastindex, 0);
            lastindex = in.a / 2 + 1;
          }
          ++pc;
          continue;
        case Inst::Backref: {
          const std::int64_t a = slots[2 * in.a - 2], b = slots[2 * in.a - 1];
          if (a < 0 || b < a || pos + (b - a) > end_) break;
          bool same = true;
          const bool ascii = in.flags & kA;
          for (std::int64_t i = 0; i < b - a && same; ++i)
            same = (in.flags & kI) ? fold(s_[a + i], ascii) == fold(s_[pos + i], ascii) : s_[a + i] == s_[pos + i];
          if (!same) break;
          pos += b - a, ++pc;
          continue;
        }
        case Inst::RepInit:
          save_counter(in.a);
          counters_[in.a] = {0, -1};
          pc = in.x;
          continue;
        case Inst::Until: {
          Count& r = counters_[in.a];
          if (r.count < in.min) {
            save_counter(in.a);
            ++r.count;
            pc = in.x;
          } else if (in.mode == 0) {
            if (r.count < in.max && pos != r.last) {
              push(Choice, pc + 1, pos);
              save_counter(in.a);
              ++r.count;
              r.last = pos;
              pc = in.x;
            } else {
              ++pc;
            }
          } else {
            // Lazy: try the tail; on failure (frame below) come back for one more.
            push(Lazy, pc, pos, -1);
            ++pc;
          }
          continue;
        }
        case Inst::Atomic: {
          const std::size_t mark = stack_.size();
          if (!run(pc + 1, pos)) break;
          commit(mark);
          pos = match_end;
          pc = in.x;
          continue;
        }
        case Inst::Look: {
          const std::size_t mark = stack_.size();
          bool found = false;
          if (!in.behind) found = run(pc + 1, pos);
          else if (pos >= in.width) found = run(pc + 1, pos - in.width);
          if (found == in.negate) {
            if (found) unwind(mark);
            break;
          }
          if (found) commit(mark);
          pc = in.x;
          continue;
        }
        case Inst::Cond: {
          const bool set = in.a <= p_.groups && slots[2 * in.a - 2] >= 0 && slots[2 * in.a - 1] >= slots[2 * in.a - 2];
          pc = set ? pc + 1 : in.x;
          continue;
        }
        case Inst::Ok:
          if (in.a == 0 && ((full && pos != end_) || (must_advance && pos == start_))) break;
          match_end = pos;
          return true;
      }
      // Failure: resume at the most recent choice.
      for (;;) {
        if (stack_.size() == base) return false;
        Frame& f = stack_.back();
        if (f.kind == Choice) {
          pc = f.pc, pos = f.a;
          stack_.pop_back();
          break;
        }
        if (f.kind == Greedy) {
          pc = f.pc + 1, pos = --f.b;
          if (f.b == f.a) stack_.pop_back();
          break;
        }
        if (f.kind == Lazy) {
          const Inst& r = p_.code[f.pc];
          if (r.op == Inst::Rep) {
            if (f.b < r.max && f.a < end_ && p_.items[r.a].matches(s_[f.a])) {
              pc = f.pc + 1, pos = ++f.a;
              ++f.b;
              break;
            }
            stack_.pop_back();
            continue;
          }
          const std::int64_t where = f.a;
          stack_.pop_back();
          Count& c = counters_[r.a];
          if (c.count >= r.max || where == c.last) continue;
          save_counter(r.a);
          ++c.count;
          c.last = where;
          pc = r.x, pos = where;
          break;
        }
        restore(f);
        stack_.pop_back();
      }
    }
  }

  const Program& p_;
  const char32_t* s_;  // ends in a 0, so s_[end_] may be read
  std::int64_t end_, start_ = 0;
  std::vector<Frame> stack_;
  std::vector<Count> counters_;
};

// Finds matches from `from` on; `must_advance` rejects an empty one at `from`.
inline bool scan(Matcher& m, const Program& p, const std::u32string& text, std::int64_t from, std::int64_t end,
                 bool must_advance, std::int64_t& start) {
  const Item* lead = nullptr;
  if (!p.code.empty() && p.code[0].op == Inst::One) {
    const Item& item = p.items[p.code[0].a];
    if (item.kind == Item::Lit && !(item.flags & kI)) lead = &item;
  }
  for (std::int64_t i = from; i <= end; ++i) {
    if (lead) {
      while (i < end && text[i] != lead->ch) ++i;
      if (i >= end) return false;
    }
    m.must_advance = must_advance && i == from;
    if (m.at(i)) return start = i, true;
  }
  return false;
}

}  // namespace detail

class Match;
class Pattern;

// ---- Match ---------------------------------------------------------------------------
class Match : public Object {
 public:
  Match(Ref<Pattern> pattern, detail::SubjectP subject, std::int64_t pos, std::int64_t endpos, std::int64_t start,
        const detail::Matcher& m)
      : re_(std::move(pattern)), subject_(std::move(subject)), pos_(pos), endpos_(endpos), lastindex_(m.lastindex) {
    marks_.reserve(m.slots.size() + 2);
    marks_.push_back(start);
    marks_.push_back(m.match_end);
    marks_.insert(marks_.end(), m.slots.begin(), m.slots.end());
  }

  Str group() const { return at(0); }
  template <class G>
  Str group(const G& g) const { return at(number(g)); }
  template <class G1, class G2, class... G>
  auto group(const G1& a, const G2& b, const G&... c) const {
    return Tuple<Str, Str, decltype(Str(at(number(c))))...>(group(a), group(b), group(c)...);
  }
  Str get(std::int64_t g, const Str& fallback = None) const {
    const Str s = at(g);
    return s.is_none() ? fallback : s;
  }
  VTuple<Str> groups(const Str& fallback = None) const {
    std::vector<Str> out;
    for (std::int64_t g = 1; g < count(); ++g) out.push_back(get(g, fallback));
    return VTuple<Str>::from(std::move(out));
  }
  Dict<Str, Str> groupdict(const Str& fallback = None) const;

  Int start() const { return Int(marks_[0]); }
  Int end() const { return Int(marks_[1]); }
  Tuple<Int, Int> span() const { return {start(), end()}; }
  template <class G>
  Int start(const G& g) const { return Int(mark(number(g), 0)); }
  template <class G>
  Int end(const G& g) const { return Int(mark(number(g), 1)); }
  template <class G>
  Tuple<Int, Int> span(const G& g) const {
    const std::int64_t n = number(g);
    return {Int(mark(n, 0)), Int(mark(n, 1))};
  }
  template <class G>
  Str __getitem__(const G& g) const { return group(g); }
  Str expand(const Str& repl) const;

  Int pos() const { return Int(pos_); }
  Int endpos() const { return Int(endpos_); }
  Str string() const { return subject_->str; }
  Ref<Pattern> re() const { return re_; }
  Any lastindex() const { return lastindex_ < 0 ? Any() : Any(Int(lastindex_)); }
  Str lastgroup() const;

  Str py_type_name() override { return "Match"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "re"; }
  Str py_repr() override {
    const std::string whole = at(0).quoted().to_std();
    std::size_t cut = 0, chars = 0;
    for (; cut < whole.size() && chars < 50; ++chars) cut += utf8_width(whole[cut]);
    return Str("<re.Match object; span=(" + std::to_string(marks_[0]) + ", " + std::to_string(marks_[1]) + "), match=" +
               whole.substr(0, cut) + ">");
  }
  Any py_getitem(const Any& key) override { return group(key); }
  Any py_getattr(std::string_view name) override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "expand") return expand(BoundArgs(name, args, {"template"}, 1).get<Str>(0));
    if (name == "groups") return Any(groups(BoundArgs(name, args, {"default"}, 0).get<Str>(0, None)));
    if (name == "groupdict") return Any(groupdict(BoundArgs(name, args, {"default"}, 0).get<Str>(0, None)));
    if (args.kw.empty() && args.pos.size() <= 1) {
      const Any g = args.pos.empty() ? Any(Int(0)) : args.pos[0];
      if (name == "group") return group(g);
      if (name == "start") return start(g);
      if (name == "end") return end(g);
      if (name == "span") return Any(span(g));
    }
    return Object::py_call_method(name, args);
  }

  // Group g's text; None if it did not take part.
  Str at(std::int64_t g) const {
    const std::int64_t a = marks_[2 * g], b = marks_[2 * g + 1];
    if (a < 0 || b < 0) return None;
    const Str& s = subject_->str;
    const std::size_t from = s.byte_offset(a);
    return Str(s.view().substr(from, s.byte_offset(std::max(a, b)) - from));
  }

 private:
  std::int64_t count() const { return static_cast<std::int64_t>(marks_.size() / 2); }
  std::int64_t mark(std::int64_t g, int side) const {
    return marks_[2 * g] < 0 || marks_[2 * g + 1] < 0 ? -1 : marks_[2 * g + side];
  }
  std::int64_t check(std::int64_t g) const {
    if (g < 0 || g >= count()) throw_error<IndexError>("no such group");
    return g;
  }
  // The group meant by an int, a name, or an Any holding either.
  template <class G>
  std::int64_t number(const G& g) const {
    if constexpr (std::same_as<G, Any>) return g.is_str() ? by_name(g.as_str()) : by_number(cast<Int>(g));
    else if constexpr (std::convertible_to<const G&, Int>) return by_number(Int(g));
    else return by_name(Str(g));
  }
  std::int64_t by_number(const Int& g) const { return check(clamp_i64(g)); }
  std::int64_t by_name(const Str& name) const;

  Ref<Pattern> re_;
  detail::SubjectP subject_;
  std::int64_t pos_, endpos_;
  int lastindex_;
  std::vector<std::int64_t> marks_;
};

namespace detail {

// A replacement template: literal text and group numbers, in turn.
struct Template {
  std::vector<std::pair<std::string, int>> parts;  // text, then the group (-1: none)
  void expand(std::string& out, const Match& m) const {
    for (const auto& [text, group] : parts) {
      out += text;
      if (group >= 0) {
        const Str s = m.at(group);
        if (!s.is_none()) out += s.view();
      }
    }
  }
};

inline Template parse_template(const Str& repl, const Program& p) {
  if (repl.is_none()) throw_type_error("decoding to str: need a bytes-like object, NoneType found");
  const std::u32string s = decode(repl.view());
  Template out;
  std::string text;
  std::size_t i = 0;
  const auto fail = [&](const std::string& message, std::size_t at) {
    throw_new<PatternError>(Str(message), Any(repl), Any(Int(static_cast<std::int64_t>(at))));
  };
  const auto group = [&](std::int64_t g, std::size_t at) {
    if (g > p.groups) fail("invalid group reference " + std::to_string(g), at);
    out.parts.emplace_back(std::move(text), static_cast<int>(g));
    text.clear();
  };
  while (i < s.size()) {
    const std::size_t here = i;
    char32_t c = s[i++];
    if (c != '\\') {
      utf8_append(text, c);
      continue;
    }
    if (i >= s.size()) fail("bad escape (end of pattern)", here);
    c = s[i++];
    if (c == 'g') {
      if (i >= s.size() || s[i] != '<') fail("missing <", i);
      const std::size_t at = ++i;
      while (i < s.size() && s[i] != '>') ++i;
      const std::u32string name = s.substr(at, i - at);
      if (i >= s.size()) fail(name.empty() ? "missing group name" : "missing >, unterminated name", at);
      ++i;
      if (name.empty()) fail("missing group name", at);
      if (std::all_of(name.begin(), name.end(), digit09)) {
        std::int64_t g = 0;
        for (char32_t d : name) g = std::min<std::int64_t>(g * 10 + (d - '0'), 1'000'000'000);
        group(g, at);
      } else {
        if (!is_identifier(name)) fail("bad character in group name " + repr_of(name), at);
        const int g = p.group_of(encode(name));
        if (g < 0) throw_error<IndexError>("unknown group name " + repr_of(name));
        group(g, at);
      }
    } else if (c == '0') {
      std::uint32_t v = 0;
      for (int n = 0; n < 2 && i < s.size() && octal(s[i]); ++n) v = v * 8 + (s[i++] - '0');
      utf8_append(text, v);
    } else if (digit09(c)) {
      int g = c - '0';
      if (i < s.size() && digit09(s[i])) {
        const char32_t d = s[i++];
        if (octal(c) && octal(d) && i < s.size() && octal(s[i])) {
          const std::uint32_t v = (c - '0') * 64 + (d - '0') * 8 + (s[i++] - '0');
          if (v > 0377) fail("octal escape value " + encode(s.substr(here, i - here)) + " outside of range 0-0o377", here);
          utf8_append(text, v);
          continue;
        }
        g = g * 10 + (d - '0');
      }
      group(g, here + 1);
    } else {
      static constexpr std::string_view names = "abfnrtv\\", values = "\a\b\f\n\r\t\v\\";
      const std::size_t k = c < 128 ? names.find(static_cast<char>(c)) : names.npos;
      if (k != names.npos) text += values[k];
      else if (ascii_letter(c)) fail("bad escape \\" + std::string(1, static_cast<char>(c)), here);
      else {
        text += '\\';
        utf8_append(text, c);
      }
    }
  }
  out.parts.emplace_back(std::move(text), -1);
  return out;
}

inline std::int64_t clamp(const Int& v, std::int64_t length) { return std::clamp<std::int64_t>(clamp_i64(v), 0, length); }
inline constexpr std::int64_t kNoEnd = INT64_MAX;

}  // namespace detail

// ---- Pattern -------------------------------------------------------------------------
class Pattern : public Object {
 public:
  detail::Program program;

  Pattern(const Str& source, unsigned flags) : source_(source) {
    detail::NodeP root = detail::Parser(source, flags, program).parse();
    detail::Compiler(program, source).run(*root);
  }

  Str pattern() const { return source_; }
  Int flags() const { return Int(static_cast<std::int64_t>(program.flags)); }
  Int groups() const { return Int(program.groups); }
  Dict<Str, Int> groupindex() const {
    Dict<Str, Int> out{};
    if (!out.get()) out = Dict<Str, Int>::make();
    for (const auto& [name, g] : program.names) out.set(Str(name), Int(g));
    return out;
  }

  Ref<Match> match(const Str& string, const Int& pos = 0, const Int& endpos = detail::kNoEnd) { return first(string, pos, endpos, 0); }
  Ref<Match> fullmatch(const Str& string, const Int& pos = 0, const Int& endpos = detail::kNoEnd) { return first(string, pos, endpos, 1); }
  Ref<Match> search(const Str& string, const Int& pos = 0, const Int& endpos = detail::kNoEnd) { return first(string, pos, endpos, 2); }

  Iter<Ref<Match>> finditer(const Str& string, const Int& pos = 0, const Int& endpos = detail::kNoEnd) {
    const detail::SubjectP s = detail::subject(string);
    const std::int64_t length = static_cast<std::int64_t>(s->text.size());
    return iterate(Ref<Pattern>(this), s, detail::clamp(pos, length), detail::clamp(endpos, length));
  }

  List<Any> findall(const Str& string, const Int& pos = 0, const Int& endpos = detail::kNoEnd) {
    List<Any> out = List<Any>::make();
    for (const Ref<Match>& m : finditer(string, pos, endpos)) {
      if (program.groups <= 1) {
        out.append(Any(m->get(program.groups, "")));
      } else {
        std::vector<Any> row;
        for (int g = 1; g <= program.groups; ++g) row.push_back(Any(m->get(g, "")));
        out.append(Any(VTuple<Any>::from(std::move(row))));
      }
    }
    return out;
  }

  List<Str> split(const Str& string, const Int& maxsplit = 0) {
    List<Str> out = List<Str>::make();
    const std::int64_t limit = clamp_i64(maxsplit);
    std::int64_t done = 0, last = 0;
    const detail::SubjectP s = detail::subject(string);
    if (limit >= 0) {
      for (const Ref<Match>& m : finditer(string)) {
        out.append(piece(*s, last, m->start().to_i64()));
        for (int g = 1; g <= program.groups; ++g) out.append(m->at(g));
        last = m->end().to_i64();
        if (++done == limit) break;
      }
    }
    out.append(piece(*s, last, static_cast<std::int64_t>(s->text.size())));
    return out;
  }

  Tuple<Str, Int> subn(const Str& repl, const Str& string, const Int& count = 0) {
    if (!repl.is_none() && repl.view().find('\\') == std::string_view::npos) {
      return replace(string, count, [&](std::string& out, const Ref<Match>&) { out += repl.view(); });
    }
    const detail::Template t = detail::parse_template(repl, program);
    return replace(string, count, [&](std::string& out, const Ref<Match>& m) { t.expand(out, *m); });
  }
  template <class F>
    requires std::invocable<F&, Ref<Match>>
  Tuple<Str, Int> subn(F&& repl, const Str& string, const Int& count = 0) {
    return replace(string, count, [&](std::string& out, const Ref<Match>& m) {
      const Str s = cast<Str>(repl(m));
      if (!s.is_none()) out += s.view();
    });
  }
  Str sub(const Str& repl, const Str& string, const Int& count = 0) { return get<0>(subn(repl, string, count)); }
  template <class F>
    requires std::invocable<F&, Ref<Match>>
  Str sub(F&& repl, const Str& string, const Int& count = 0) {
    return get<0>(subn(std::forward<F>(repl), string, count));
  }

  [[gnu::cold]] Any py_getattr(std::string_view name) override {
    if (name == "pattern") return pattern();
    if (name == "flags") return flags();
    if (name == "groups") return groups();
    if (name == "groupindex") return Any(groupindex());
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    const bool all = name == "findall", each = name == "finditer", full = name == "fullmatch", start = name == "match";
    if (all || each || full || start || name == "search") {
      const BoundArgs a(name, args, {"string", "pos", "endpos"}, 1);
      const Str s = a.get<Str>(0);
      const Int from = a.has(1) ? to_index(a[1]) : Int(0), to = a.has(2) ? to_index(a[2]) : Int(detail::kNoEnd);
      if (all) return Any(findall(s, from, to));
      if (each) return Any(finditer(s, from, to));
      return Any(full ? fullmatch(s, from, to) : start ? match(s, from, to) : search(s, from, to));
    }
    if (name == "split") {
      const BoundArgs a(name, args, {"string", "maxsplit"}, 1);
      return Any(split(a.get<Str>(0), a.has(1) ? to_index(a[1]) : Int(0)));
    }
    if (name == "sub" || name == "subn") {
      const BoundArgs a(name, args, {"repl", "string", "count"}, 2);
      const Int count = a.has(2) ? to_index(a[2]) : Int(0);
      const auto result = a[0].is_str() ? subn(a[0].as_str(), a.get<Str>(1), count)
                                        : subn([&](const Ref<Match>& m) { return a[0].call(Any(m)); }, a.get<Str>(1), count);
      return name == "sub" ? Any(get<0>(result)) : Any(result);
    }
    return Object::py_call_method(name, args);
  }
  Str py_type_name() override { return "Pattern"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "re"; }
  Str py_repr() override {
    const std::string whole = source_.quoted().to_std();
    std::size_t cut = 0, chars = 0;
    for (; cut < whole.size() && chars < 200; ++chars) cut += utf8_width(whole[cut]);
    std::string out = "re.compile(" + whole.substr(0, cut);
    static constexpr std::pair<unsigned, const char*> names[] = {
        {detail::kI, "re.IGNORECASE"}, {detail::kM, "re.MULTILINE"}, {detail::kS, "re.DOTALL"},
        {detail::kX, "re.VERBOSE"}, {detail::kA, "re.ASCII"}};
    const char* separator = ", ";
    for (const auto& [flag, name] : names) {
      if (program.flags & flag) {
        out += separator;
        out += name;
        separator = "|";
      }
    }
    return Str(out + ")");
  }
  bool py_eq(const Any& other) override {
    const auto* o = dynamic_cast<const Pattern*>(other.is_none() ? nullptr : other.object());
    return o && o->program.flags == program.flags && o->source_.view() == source_.view();
  }
  Int py_hash() override { return Int(hash_bytes(source_.view()) ^ static_cast<std::int64_t>(program.flags)); }

 private:
  static Str piece(const detail::Subject& s, std::int64_t a, std::int64_t b) {
    const std::size_t from = s.str.byte_offset(a);
    return Str(s.str.view().substr(from, s.str.byte_offset(std::max(a, b)) - from));
  }

  // how: 0 match, 1 fullmatch, 2 search.
  Ref<Match> first(const Str& string, const Int& pos, const Int& endpos, int how) {
    const detail::SubjectP s = detail::subject(string);
    const std::int64_t length = static_cast<std::int64_t>(s->text.size());
    const std::int64_t from = detail::clamp(pos, length), end = detail::clamp(endpos, length);
    if (from > end) return None;
    // A shortened subject needs its own 0 terminator only for lookups at `end`,
    // which every use guards.
    detail::Matcher m(program, s->text, end);
    m.full = how == 1;
    std::int64_t start = from;
    const bool found = how == 2 ? detail::scan(m, program, s->text, from, end, false, start) : m.at(from);
    if (!found) return None;
    return Ref<Match>(new Match(Ref<Pattern>(this), s, from, end, start, m));
  }

  static Iter<Ref<Match>> iterate(Ref<Pattern> self, detail::SubjectP s, std::int64_t pos, std::int64_t end) {
    detail::Matcher m(self->program, s->text, end);
    std::int64_t from = pos, start = 0;
    bool must_advance = false;
    while (from <= end && detail::scan(m, self->program, s->text, from, end, must_advance, start)) {
      from = m.match_end;
      must_advance = from == start;
      co_yield Ref<Match>(new Match(self, s, pos, end, start, m));
    }
  }

  template <class Put>
  Tuple<Str, Int> replace(const Str& string, const Int& count, Put put) {
    const detail::SubjectP s = detail::subject(string);
    const std::int64_t limit = clamp_i64(count);
    std::int64_t done = 0, last = 0;
    std::string out;
    if (limit >= 0) {
      for (const Ref<Match>& m : finditer(string)) {
        out += piece(*s, last, m->start().to_i64()).view();
        put(out, m);
        last = m->end().to_i64();
        if (++done == limit) break;
      }
    }
    if (done == 0) return {string, Int(0)};
    out += piece(*s, last, static_cast<std::int64_t>(s->text.size())).view();
    return {Str(out), Int(done)};
  }

  Str source_;
};

inline std::int64_t Match::by_name(const Str& name) const {
  const int g = re_->program.group_of(name.view());
  if (g < 0) throw_error<IndexError>("no such group");
  return g;
}
inline Dict<Str, Str> Match::groupdict(const Str& fallback) const {
  Dict<Str, Str> out = Dict<Str, Str>::make();
  for (const auto& [name, g] : re_->program.names) out.set(Str(name), get(g, fallback));
  return out;
}
inline Str Match::lastgroup() const {
  for (const auto& [name, g] : re_->program.names)
    if (g == lastindex_) return Str(name);
  return None;
}
inline Str Match::expand(const Str& repl) const {
  std::string out;
  detail::parse_template(repl, re_->program).expand(out, *this);
  return Str(out);
}
inline Any Match::py_getattr(std::string_view name) {
  if (name == "string") return string();
  if (name == "re") return Any(re_);
  if (name == "pos") return pos();
  if (name == "endpos") return endpos();
  if (name == "lastindex") return lastindex();
  if (name == "lastgroup") return lastgroup();
  return Object::py_getattr(name);
}

// ---- Module functions ----------------------------------------------------------------
namespace detail {
inline std::map<std::pair<std::string, std::int64_t>, Ref<Pattern>>& cache() {
  static std::map<std::pair<std::string, std::int64_t>, Ref<Pattern>> patterns;
  return patterns;
}
}  // namespace detail

inline Ref<Pattern> compile(const Str& pattern, const Int& flags = 0) {
  if (pattern.is_none()) throw_type_error("first argument must be string or compiled pattern");
  const std::pair<std::string, std::int64_t> key(pattern.to_std(), clamp_i64(flags));
  auto& cache = detail::cache();
  if (const auto it = cache.find(key); it != cache.end()) return it->second;
  Ref<Pattern> p(new Pattern(pattern, static_cast<unsigned>(key.second)));
  if (cache.size() >= 512) cache.clear();
  cache.emplace(key, p);
  return p;
}
inline Ref<Pattern> compile(const Ref<Pattern>& pattern, const Int& flags = 0) {
  if (!(flags == Int(0))) throw_error<ValueError>("cannot process flags argument with a compiled pattern");
  if (!pattern) throw_type_error("first argument must be string or compiled pattern");
  return pattern;
}
// A pattern only known at run time: a str or a compiled Pattern.
template <std::same_as<Any> A>
Ref<Pattern> compile(const A& pattern, const Int& flags = 0) {
  if (pattern.template is<Str>() && !pattern.is_none()) return compile(cast<Str>(pattern), flags);
  if (pattern.is_none() || type_name(pattern) != "Pattern")
    throw_type_error("first argument must be string or compiled pattern");
  return compile(cast<Ref<Pattern>>(pattern), flags);
}
// The text argument of the module functions: a str, also one inside an Any.
struct Text {
  Str value;
  Text(const Str& s) : value(s) {}
  template <std::size_t N>
  Text(const char (&s)[N]) : value(s) {}
  Text(const Any& s) {
    if (s.is<Bytes>() || s.is<ByteArray>())
      throw_type_error("cannot use re on a bytes-like object (PyToCPP supports only str here)");
    if (s.is_none() || !s.is<Str>())
      throw_type_error(fmt("expected string or bytes-like object, got '{}'", type_name(s)).view());
    value = cast<Str>(s);
  }
};
inline void purge() { detail::cache().clear(); }

// `P` is str or Pattern.
template <class P>
Ref<Match> match(const P& pattern, const Text& text, const Int& flags = 0) { return compile(pattern, flags)->match(text.value); }
template <class P>
Ref<Match> fullmatch(const P& pattern, const Text& text, const Int& flags = 0) { return compile(pattern, flags)->fullmatch(text.value); }
template <class P>
Ref<Match> search(const P& pattern, const Text& text, const Int& flags = 0) { return compile(pattern, flags)->search(text.value); }
template <class P>
Iter<Ref<Match>> finditer(const P& pattern, const Text& text, const Int& flags = 0) { return compile(pattern, flags)->finditer(text.value); }
template <class P>
List<Any> findall(const P& pattern, const Text& text, const Int& flags = 0) { return compile(pattern, flags)->findall(text.value); }
template <class P>
List<Str> split(const P& pattern, const Text& text, const Int& maxsplit = 0, const Int& flags = 0) {
  return compile(pattern, flags)->split(text.value, maxsplit);
}
template <class P, class R>
Str sub(const P& pattern, R&& repl, const Text& text, const Int& count = 0, const Int& flags = 0) {
  return compile(pattern, flags)->sub(std::forward<R>(repl), text.value, count);
}
template <class P, class R>
Tuple<Str, Int> subn(const P& pattern, R&& repl, const Text& text, const Int& count = 0, const Int& flags = 0) {
  return compile(pattern, flags)->subn(std::forward<R>(repl), text.value, count);
}

inline Str escape(const Str& pattern) {
  static constexpr std::string_view special = "()[]{}?*+-|^$\\.&~# \t\n\r\v\f";
  std::string out;
  for (char c : pattern.view()) {
    if (special.find(c) != special.npos) out += '\\';
    out += c;
  }
  return Str(out);
}

}  // namespace py::re

namespace py {
// m[g]
template <class G>
Str index(const Ref<re::Match>& m, const G& g) {
  return m->group(g);
}
}  // namespace py
