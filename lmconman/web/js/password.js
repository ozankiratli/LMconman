// The password checklist: which rules a password meets as it is typed, with
// the thresholds the backend sends in api/auth/options. The characters are
// counted as the backend's passwords.py counts them, as far as JavaScript's
// Unicode properties match Python's; the backend still decides.

export const RULES = ["length", "spaces", "uppercase", "lowercase", "digits", "symbols"];

// PASSWORD as the backend checks it: in NFC, with whitespace at either end
// removed.
export function normalized(password) {
  return password.normalize("NFC").trim();
}

// Whether PASSWORD meets each rule, by name, against THRESHOLDS.
export function checklist(password, thresholds) {
  const characters = [...normalized(password)];
  const count = (pattern) => characters.filter((c) => pattern.test(c)).length;
  return {
    length: characters.length >= thresholds.length,
    spaces: !characters.some((c) => /\s/u.test(c)),
    uppercase: count(/\p{Uppercase}/u) >= thresholds.uppercase,
    lowercase: count(/\p{Lowercase}/u) >= thresholds.lowercase,
    digits: count(/\p{Nd}/u) >= thresholds.digits,
    symbols: count(/[^\p{L}\p{N}\s]/u) >= thresholds.symbols,
  };
}

// Each rule's line in the checklist, by name.
export function ruleLabels(thresholds) {
  const some = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  return {
    length: `At least ${some(thresholds.length, "character", "characters")}`,
    spaces: "No spaces",
    uppercase: some(thresholds.uppercase, "uppercase letter", "uppercase letters"),
    lowercase: some(thresholds.lowercase, "lowercase letter", "lowercase letters"),
    digits: some(thresholds.digits, "digit", "digits"),
    symbols: some(thresholds.symbols, "symbol", "symbols"),
  };
}
