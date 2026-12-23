// Loaded before the first paint, so that a dark page does not begin with a white flash.
const theme = localStorage.getItem("theme");
if (theme) document.documentElement.dataset.theme = theme;
