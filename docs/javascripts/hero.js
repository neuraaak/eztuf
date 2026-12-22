// Fill the home page hero with hexadecimal digits, like the hashes and
// signatures eztuf checks, and light them up around the pointer.
// Purely decorative: without this script the hero keeps its gradient.

document$.subscribe(() => {
  const hero = document.querySelector(".ezt-hero");
  if (!hero || hero.querySelector(".ezt-hero__digits")) return;

  const digits = document.createElement("div");
  digits.className = "ezt-hero__digits";
  digits.setAttribute("aria-hidden", "true");
  const bytes = crypto.getRandomValues(new Uint8Array(6000));
  digits.textContent = Array.from(bytes, (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join(" ");
  hero.prepend(digits);

  hero.addEventListener("pointermove", (event) => {
    const box = hero.getBoundingClientRect();
    hero.style.setProperty("--x", `${event.clientX - box.left}px`);
    hero.style.setProperty("--y", `${event.clientY - box.top}px`);
  });
});
