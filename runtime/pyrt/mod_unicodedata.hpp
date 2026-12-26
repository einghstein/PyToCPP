// Python's unicodedata, without lookup(), numeric() and the like.
#pragma once

#include <algorithm>
#include <string>
#include <vector>

#include "pyrt.hpp"
#include "unicode_data.hpp"
#include "unicode_names.hpp"

namespace py::unicodedata {

inline const Str unidata_version = data::kVersion;

namespace detail {
inline char32_t one(const Str& s, const char* function) {
  if (s.size() != 1) {
    throw_type_error(std::string(function) + (std::string_view(function) == "name" ? "() argument 1" : "() argument") +
                     " must be a unicode character, not str");
  }
  return s.code_point(0);
}
inline std::uint64_t run(char32_t c) {
  return *(std::upper_bound(std::begin(data::kRuns), std::end(data::kRuns), std::uint64_t(c) << 18 | 0x3FFFF) - 1);
}
inline int combining(char32_t c) { return static_cast<int>(run(c) & 0xFF); }

constexpr char32_t kS = 0xAC00, kL = 0x1100, kV = 0x1161, kT = 0x11A7;  // Hangul is computed
inline bool hangul(char32_t c) { return c >= kS && c < kS + 11172; }

inline std::string_view decomposition(char32_t c) {
  const auto* at = std::lower_bound(std::begin(data::kDecomposed), std::end(data::kDecomposed), std::uint64_t(c) << 32);
  if (at == std::end(data::kDecomposed) || *at >> 32 != c) return {};
  const std::string_view rest(data::kDecomposition + (*at & 0xFFFFFFFF));
  return rest.substr(0, rest.find(';'));
}
inline void decompose(char32_t c, bool compatible, std::vector<char32_t>& out) {
  if (c < 0xA0) return out.push_back(c);
  if (hangul(c)) {
    const char32_t i = c - kS;
    out.push_back(kL + i / 588);
    out.push_back(kV + i % 588 / 28);
    if (i % 28) out.push_back(kT + i % 28);
    return;
  }
  std::string_view text = decomposition(c);
  if (text.empty() || (text[0] == '<' && !compatible)) return out.push_back(c);
  if (text[0] == '<') text.remove_prefix(text.find('>') + 2);
  while (!text.empty()) {
    const std::size_t end = std::min(text.find(' '), text.size());
    decompose(static_cast<char32_t>(std::stoul(std::string(text.substr(0, end)), nullptr, 16)), compatible, out);
    text.remove_prefix(std::min(end + 1, text.size()));
  }
}
inline char32_t compose(char32_t a, char32_t b) {  // 0: they do not combine
  if (a >= kL && a < kL + 19 && b >= kV && b < kV + 21) return kS + ((a - kL) * 21 + (b - kV)) * 28;
  if (hangul(a) && (a - kS) % 28 == 0 && b > kT && b < kT + 28) return a + (b - kT);
  const auto* at = std::lower_bound(std::begin(data::kComposed), std::end(data::kComposed), std::pair(a, b),
                                    [](const data::Pair& p, const auto& x) { return std::pair(p.first, p.second) < x; });
  return at != std::end(data::kComposed) && at->first == a && at->second == b ? at->whole : 0;
}
}  // namespace detail

inline Str category(const Str& c) { return data::kCategories[detail::run(detail::one(c, "category")) >> 13 & 31]; }
inline Str bidirectional(const Str& c) { return data::kDirections[detail::run(detail::one(c, "bidirectional")) >> 8 & 31]; }
inline Str east_asian_width(const Str& c) {
  const std::uint32_t key = static_cast<std::uint32_t>(detail::one(c, "east_asian_width")) << 3 | 7;
  return data::kWidths[*(std::upper_bound(std::begin(data::kWidthRuns), std::end(data::kWidthRuns), key) - 1) & 7];
}
inline Int combining(const Str& c) { return detail::combining(detail::one(c, "combining")); }
inline Str decomposition(const Str& c) { return Str(std::string(detail::decomposition(detail::one(c, "decomposition")))); }

inline Str normalize(const Str& form, const Str& text) {
  const std::string_view f = form.view();
  if (f != "NFC" && f != "NFD" && f != "NFKC" && f != "NFKD") throw_value_error("invalid normalization form");
  if (static_cast<std::size_t>(text.size()) == text.view().size()) return text;  // ASCII
  std::vector<char32_t> chars;
  for (std::int64_t i = 0, n = text.size(); i < n; ++i) detail::decompose(text.code_point(i), f.size() == 4, chars);
  for (std::size_t i = 0; i < chars.size();) {  // marks in the order of their classes
    std::size_t end = i;
    while (end < chars.size() && detail::combining(chars[end])) ++end;
    std::stable_sort(chars.begin() + static_cast<std::ptrdiff_t>(i), chars.begin() + static_cast<std::ptrdiff_t>(end),
                     [](char32_t a, char32_t b) { return detail::combining(a) < detail::combining(b); });
    i = end + 1;
  }
  if (f.back() == 'C') {
    std::vector<char32_t> out;
    std::size_t starter = std::string::npos;
    int last = 0;
    for (const char32_t c : chars) {
      const int cls = detail::combining(c);
      if (starter != std::string::npos && (out.size() == starter + 1 || (last != 0 && last < cls))) {
        if (const char32_t whole = detail::compose(out[starter], c)) {
          out[starter] = whole;
          continue;
        }
      }
      if (!cls) starter = out.size();
      last = cls;
      out.push_back(c);
    }
    chars = std::move(out);
  }
  std::string result;
  for (const char32_t c : chars) result += Str::from_code_point(c).view();
  return Str(result);
}
inline bool is_normalized(const Str& form, const Str& text) { return normalize(form, text) == text; }

namespace detail {
inline std::string name(char32_t c) {
  char hex[16];
  std::snprintf(hex, sizeof hex, "%X", static_cast<unsigned>(c));
  if (hangul(c)) {
    static constexpr const char* first[] = {"G", "GG", "N", "D", "DD", "R", "M", "B", "BB", "S", "SS", "", "J", "JJ", "C", "K", "T", "P", "H"};
    static constexpr const char* vowel[] = {"A", "AE", "YA", "YAE", "EO", "E", "YEO", "YE", "O", "WA", "WAE", "OE", "YO", "U", "WEO", "WE", "WI", "YU", "EU", "YI", "I"};
    static constexpr const char* last[] = {"", "G", "GG", "GS", "N", "NJ", "NH", "D", "L", "LG", "LM", "LB", "LS", "LT", "LP", "LH", "M", "B", "BS", "S", "SS", "NG", "J", "C", "K", "T", "P", "H"};
    const unsigned i = c - kS;
    return std::string("HANGUL SYLLABLE ") + first[i / 588] + vowel[i % 588 / 28] + last[i % 28];
  }
  for (const auto& range : data::kIdeographs) {
    if (c >= range[0] && c <= range[1]) return std::string("CJK UNIFIED IDEOGRAPH-") + hex;
  }
  // Halve the text; every line starts with its code point.
  const std::string_view all(data::kNames, sizeof data::kNames - 1);
  std::size_t low = 0, high = all.size();
  while (low < high) {
    const std::size_t middle = low + (high - low) / 2;
    std::size_t line = middle == 0 ? std::string_view::npos : all.rfind('\n', middle - 1);
    line = line == std::string_view::npos ? 0 : line + 1;
    const std::size_t mark = all.find(';', line), end = all.find('\n', mark);
    const char32_t code = static_cast<char32_t>(std::stoul(std::string(all.substr(line, mark - line)), nullptr, 16));
    if (code == c) return std::string(all.substr(mark + 1, end - mark - 1));
    if (code < c) low = end + 1;
    else high = line;
  }
  return "";
}
}  // namespace detail
inline Str name(const Str& c) {
  const std::string found = detail::name(detail::one(c, "name"));
  if (found.empty()) throw_value_error("no such name");
  return Str(found);
}
template <class D>
Any name(const Str& c, const D& fallback) {
  const std::string found = detail::name(detail::one(c, "name"));
  return found.empty() ? Any(fallback) : Any(Str(found));
}

}  // namespace py::unicodedata
