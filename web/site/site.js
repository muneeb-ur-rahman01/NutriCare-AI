// Mobile navigation toggle and features-page table-of-contents highlighting.
(function () {
  const header = document.querySelector(".site-header");
  const toggle = document.querySelector(".menu-toggle");
  if (header && toggle) {
    toggle.addEventListener("click", () => {
      const open = header.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }
  const year = document.getElementById("year");
  if (year) year.textContent = new Date().getFullYear();

  const links = [...document.querySelectorAll(".toc a")];
  if (links.length && "IntersectionObserver" in window) {
    const byId = new Map(links.map((a) => [a.getAttribute("href").slice(1), a]));
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          links.forEach((a) => a.classList.remove("active"));
          byId.get(e.target.id)?.classList.add("active");
        }
      });
    }, { rootMargin: "-30% 0px -60% 0px" });
    byId.forEach((_, id) => { const el = document.getElementById(id); if (el) io.observe(el); });
  }

  // Role/permission matrix on the features page, loaded from the public /auth/rbac endpoint.
  const matrix = document.getElementById("rbac-matrix");
  if (matrix) {
    fetch("/auth/rbac").then((r) => r.json()).then((data) => {
      const roles = data.roles.map((r) => r.role);
      const head = `<thead><tr><th scope="col">Permission</th>${data.roles.map((r) => `<th scope="col">${r.label}</th>`).join("")}</tr></thead>`;
      const body = data.permissions.map((p) => `<tr><td><strong>${p.id}</strong><small>${p.description}</small></td>${
        roles.map((role) => {
          const has = data.roles.find((r) => r.role === role).permissions.includes(p.id);
          return has ? `<td class="yes" aria-label="allowed">&#10003;</td>` : `<td class="no" aria-label="not allowed">&ndash;</td>`;
        }).join("")}</tr>`).join("");
      matrix.innerHTML = `<table class="matrix">${head}<tbody>${body}</tbody></table>`;
    }).catch(() => { matrix.innerHTML = `<p class="muted" style="padding:1rem">The permission matrix could not be loaded.</p>`; });
  }
})();
