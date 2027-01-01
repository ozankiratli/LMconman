// The button that shows the manual's contents on a phone, where they are hidden once
// this script runs, and hidden again when a link in them is chosen. Without it they stand
// above the page.
document.documentElement.classList.add("scripted");
document.addEventListener("DOMContentLoaded", function () {
  var button = document.querySelector(".contents-button");

  function show(open) {
    document.documentElement.classList.toggle("contents-open", open);
    button.setAttribute("aria-expanded", String(open));
  }

  button.hidden = false;
  button.addEventListener("click", function () {
    show(button.getAttribute("aria-expanded") !== "true");
  });
  document.getElementById("contents").addEventListener("click", function (event) {
    if (event.target.closest("a")) show(false);
  });
});
