(function () {
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.querySelector(".nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  if (document.querySelector("[data-plan]")) {
    fetch("/api/plans/")
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (!data || !data.packages) return;
        data.packages.forEach(function (item) {
          var card = document.querySelector('[data-plan="' + item.key + '"]');
          if (!card) return;
          var title = card.querySelector("h2");
          var price = card.querySelector(".price");
          var cap = card.querySelector(".cap");
          if (title) title.textContent = item.name;
          if (price) price.textContent = item.price_label || item.name;
          if (cap) cap.textContent = item.summary || cap.textContent;
        });
      })
      .catch(function () {});
  }

  var page = document.body.getAttribute("data-page");
  document.querySelectorAll(".nav a[data-page]").forEach(function (link) {
    if (link.getAttribute("data-page") === page) {
      link.setAttribute("aria-current", "page");
    }
  });

  var form = document.querySelector("#request-form");
  if (!form) return;

  var success = document.querySelector("#request-ready");
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var valid = true;
    form.querySelectorAll("[required]").forEach(function (field) {
      var message = field.parentElement.querySelector(".error");
      var empty = !String(field.value || "").trim();
      var badEmail = field.type === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(field.value);
      if (empty || badEmail) {
        valid = false;
        if (message) message.textContent = empty ? "This field is required." : "Enter a valid email.";
      } else if (message) {
        message.textContent = "";
      }
    });
    if (!valid) return;

    var data = new FormData(form);
    var summary = [
      "Name: " + data.get("name"),
      "Email: " + data.get("email"),
      "Company: " + data.get("company"),
      "Package: " + data.get("package"),
      "",
      String(data.get("message") || "")
    ].join("\n");

    var output = document.querySelector("#request-summary");
    if (output) output.textContent = summary;
    form.hidden = true;
    if (success) success.hidden = false;
  });

  var copy = document.querySelector("#copy-request");
  if (copy) {
    copy.addEventListener("click", function () {
      var text = document.querySelector("#request-summary");
      if (!text) return;
      navigator.clipboard.writeText(text.textContent || "").then(function () {
        copy.textContent = "Copied";
      });
    });
  }
})();
