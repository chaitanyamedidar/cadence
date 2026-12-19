// Temporary: lets you compare the two colour palettes. Remove once one is chosen.
const NAMES = { a: "Palette 1: Care Teal", b: "Palette 2: Real Teal" };
const apply = (t) => { document.documentElement.dataset.theme = t; localStorage.setItem("theme", t); button.textContent = NAMES[t]; };
const button = Object.assign(document.createElement("button"), { id: "palette", title: "Switch colour palette" });
button.onclick = () => apply(document.documentElement.dataset.theme === "b" ? "a" : "b");
document.querySelector("nav").append(button);
apply(new URLSearchParams(location.search).get("theme") || localStorage.getItem("theme") || "b");
