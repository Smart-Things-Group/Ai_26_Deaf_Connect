// Keep the order of server sentence events while removing only the last sign.
(function (root) {
  "use strict";
  function removeLastSign(pending) {
    if (!pending || !pending.parts || !pending.parts.length) return null;
    var parts = pending.parts.map(function (part) {
      return { id: part.id, text: part.text,
        words: Array.isArray(part.words) ? part.words.slice() : [] };
    });
    var last = parts[parts.length - 1];
    if (last.words.length) {
      last.words.pop();
      if (last.words.length) last.text = last.words.join(" ");
      else parts.pop();
    } else parts.pop();
    if (!parts.length) return null;
    return { parts: parts,
      id: parts.map(function (part) { return part.id; }).join("|"),
      text: parts.map(function (part) { return part.text; }).join(" ") };
  }
  root.DcvSignReview = { removeLastSign: removeLastSign };
  if (typeof module !== "undefined" && module.exports) module.exports = root.DcvSignReview;
})(typeof window !== "undefined" ? window : globalThis);
