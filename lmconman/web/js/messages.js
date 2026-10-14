// What a refusal says to the person, by its key. A key without words of its
// own is shown as it is.

const WORDS = {
  unreachable: "LMconman did not answer. Check your connection and try again.",
  wrong_credentials: "That username and password do not match an account.",
  deactivated: "This account is deactivated. Ask your administrator to reactivate it.",
  sign_up_closed: "Sign-up is closed. Ask your administrator for an account.",
  password_login_off: "Signing in with a password is turned off here.",
  username_taken: "That username is taken. Choose another.",
  username_invalid: "A username is 1 to 50 lowercase letters, digits, - or _.",
  password_weak: "The password does not meet every rule below.",
  passwords_differ: "The two passwords are not the same.",
  session_invalid: "You were signed out. Sign in again.",
  origin_refused: "This page's address is not the one LMconman is set up for. Open it at its own address.",
  request_invalid: "Something in the form is missing or not right.",
};

export function refusal(key) {
  return WORDS[key] || `Something went wrong (${key}).`;
}
