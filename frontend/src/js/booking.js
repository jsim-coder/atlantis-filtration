(function () {
  var form = document.getElementById("booking-form");
  if (!form) {
    return;
  }
  var note = document.getElementById("booking-note");
  var button = form.querySelector("button[type='submit']");
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!button || !note) {
      return;
    }
    button.disabled = true;
    note.textContent = "";
    var payload = {
      phone: form.phone.value,
      email: form.email.value,
      suburb: form.suburb.value,
      company_website: form.company_website.value
    };
    fetch("/api/bookings", {
      method: "POST",
      headers: {"content-type": "application/json"},
      body: JSON.stringify(payload)
    }).then(function (response) {
      return response.json().then(function (body) {
        note.textContent = (body && body.message) || "We could not save that booking. Please try again.";
        if (!response.ok) {
          button.disabled = false;
        }
      }, function () {
        note.textContent = "We could not save that booking. Please try again.";
        button.disabled = false;
      });
    }).catch(function () {
      note.textContent = "We could not save that booking. Please try again.";
      button.disabled = false;
    });
  });
})();
