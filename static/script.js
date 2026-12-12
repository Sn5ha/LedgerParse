/* Invoice Data Extractor - browser logic (plain JavaScript, no frameworks).
 *
 * Flow: choose file / paste text -> POST /api/extract -> show the result in an
 * editable form -> Revalidate (POST /api/validate) -> Export CSV (POST /api/export).
 * All text from the server is inserted with textContent/value (never innerHTML),
 * so a malicious invoice cannot inject HTML or scripts into the page.
 */
(function () {
  "use strict";

  var MAX_MB = parseInt(document.body.dataset.maxMb, 10) || 10;
  var ALLOWED = ["pdf", "jpg", "jpeg", "png"];
  var $ = function (id) { return document.getElementById(id); };

  var selectedFile = null;   // file chosen on the upload page
  var previewUrl = null;     // object URL for the preview (revoked when replaced)
  var reviewFields = [];

  // ---------- small helpers ----------
  function show(el, visible) { el.hidden = !visible; }

  function makeEl(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
  }

  function showError(id, message) {
    var box = $(id);
    box.textContent = message || "";
    show(box, !!message);
  }

  function fmt(value) {
    return value === null || value === undefined ? "\u2014" : Number(value).toFixed(2);
  }

  // ---------- upload page ----------
  function chooseFile(file) {
    showError("upload-error", "");
    if (!file) { return; }
    var ext = file.name.split(".").pop().toLowerCase();
    if (ALLOWED.indexOf(ext) === -1) {
      showError("upload-error", "Unsupported file type. Please choose a PDF, JPG, JPEG or PNG file.");
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      showError("upload-error", "File is too large (maximum " + MAX_MB + " MB).");
      return;
    }
    selectedFile = file;
    $("file-name").textContent = "Selected: " + file.name;
    show($("file-name"), true);
  }

  var dropzone = $("dropzone");
  $("file-input").addEventListener("change", function (e) { chooseFile(e.target.files[0]); });
  ["dragenter", "dragover"].forEach(function (name) {
    dropzone.addEventListener(name, function (e) { e.preventDefault(); dropzone.classList.add("drag"); });
  });
  ["dragleave", "drop"].forEach(function (name) {
    dropzone.addEventListener(name, function (e) { e.preventDefault(); dropzone.classList.remove("drag"); });
  });
  dropzone.addEventListener("drop", function (e) {
    if (e.dataTransfer && e.dataTransfer.files.length) { chooseFile(e.dataTransfer.files[0]); }
  });

  function setBusy(busy) {
    $("extract-btn").disabled = busy;
    show($("spinner"), busy);
  }

  // Server errors are JSON: {"error": "..."}
  function readJson(response) {
    return response.json().catch(function () { return {}; }).then(function (data) {
      if (!response.ok) { throw new Error(data.error || "Request failed (" + response.status + ")."); }
      return data;
    });
  }

  function networkMessage(err) {
    return err instanceof TypeError ? "Could not reach the server. Is the app running?" : err.message;
  }

  $("extract-btn").addEventListener("click", function () {
    var text = $("text-input").value.trim();
    if (!selectedFile && !text) {
      showError("upload-error", "Please choose a file or paste invoice text.");
      return;
    }
    showError("upload-error", "");
    var form = new FormData();
    if (selectedFile) { form.append("file", selectedFile); } else { form.append("text", text); }

    setBusy(true);
    fetch("/api/extract", { method: "POST", body: form })
      .then(readJson)
      .then(function (data) { openReview(data, selectedFile, text); })
      .catch(function (err) { showError("upload-error", networkMessage(err)); })
      .then(function () { setBusy(false); });
  });

  // ---------- review page ----------
  function openReview(data, file, pastedText) {
    renderPreview(file, pastedText);
    $("raw-text").textContent = data.raw_text || "";
    $("method-badge").textContent = {
      pdf_text: "Read with PDF text extraction", ocr: "Read with OCR", pasted_text: "Pasted text"
    }[data.method] || data.method;
    reviewFields = data.review_fields || [];
    fillForm(data.invoice);
    renderValidation(data.validation);
    showError("review-error", "");
    show($("upload-view"), false);
    show($("review-view"), true);
    window.scrollTo(0, 0);
  }

  function renderPreview(file, pastedText) {
    var box = $("preview");
    box.textContent = "";
    if (previewUrl) { URL.revokeObjectURL(previewUrl); previewUrl = null; }
    if (!file) { box.appendChild(makeEl("pre", "", pastedText)); return; }
    previewUrl = URL.createObjectURL(file);
    if (file.name.toLowerCase().endsWith(".pdf")) {
      var frame = document.createElement("iframe");
      frame.src = previewUrl;
      frame.title = "Original invoice (PDF)";
      box.appendChild(frame);
      var link = makeEl("a", "open-link", "Preview not showing? Open the PDF in a new tab");
      link.href = previewUrl; link.target = "_blank"; link.rel = "noopener";
      box.appendChild(link);
    } else {
      var img = document.createElement("img");
      img.src = previewUrl;
      img.alt = "Original invoice image";
      box.appendChild(img);
    }
  }

  function setValue(key, value) {
    var input = document.querySelector('[data-field="' + key + '"]');
    input.value = value === null || value === undefined ? "" : value;
  }

  function markReview() {
    document.querySelectorAll(".field").forEach(function (field) {
      var key = field.dataset.key;
      var label = field.querySelector("label");
      var old = label.querySelector(".flag-inline");
      if (old) { old.remove(); }
      var flagged = reviewFields.indexOf(key) !== -1;
      field.classList.toggle("needs-review", flagged);
      if (flagged) { label.appendChild(makeEl("span", "flag-inline", "Check")); }
    });
  }

  function fillForm(invoice) {
    ["vendor", "invoice_number", "invoice_date", "due_date", "currency",
     "subtotal", "tax", "tax_rate", "discount", "shipping", "total"].forEach(function (k) {
      setValue(k, invoice[k]);
    });
    $("items-body").textContent = "";
    (invoice.line_items || []).forEach(addItemRow);
    if (reviewFields.indexOf("line_items") !== -1 && !(invoice.line_items || []).length) { addItemRow({}); }
    markReview();
  }

  function addItemRow(item) {
    var tr = document.createElement("tr");
    [["description", "Description"], ["quantity", "Quantity"], ["unit_price", "Unit price"], ["amount", "Amount"]]
      .forEach(function (col) {
        var td = document.createElement("td");
        var input = document.createElement("input");
        input.type = "text";
        input.dataset.item = col[0];
        input.setAttribute("aria-label", col[1]);
        if (col[0] !== "description") { input.inputMode = "decimal"; }
        var v = item[col[0]];
        input.value = v === null || v === undefined ? "" : v;
        td.appendChild(input);
        tr.appendChild(td);
      });
    var last = document.createElement("td");
    var del = makeEl("button", "icon-btn", "\u00d7");
    del.type = "button";
    del.setAttribute("aria-label", "Remove line");
    del.addEventListener("click", function () { tr.remove(); });
    last.appendChild(del);
    tr.appendChild(last);
    $("items-body").appendChild(tr);
  }
  $("add-item-btn").addEventListener("click", function () { addItemRow({}); });

  // Read the (possibly edited) form back into the fixed JSON structure.
  function collectInvoice() {
    var invoice = { line_items: [] };
    document.querySelectorAll("[data-field]").forEach(function (input) {
      invoice[input.dataset.field] = input.value.trim();
    });
    document.querySelectorAll("#items-body tr").forEach(function (tr) {
      var item = {};
      tr.querySelectorAll("[data-item]").forEach(function (input) { item[input.dataset.item] = input.value.trim(); });
      if (Object.keys(item).some(function (k) { return item[k] !== ""; })) { invoice.line_items.push(item); }
    });
    return invoice;
  }

  function postJson(url, body) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  }

  $("revalidate-btn").addEventListener("click", function () {
    showError("review-error", "");
    postJson("/api/validate", collectInvoice()).then(readJson)
      .then(function (data) { renderValidation(data.validation); })
      .catch(function (err) { showError("review-error", networkMessage(err)); });
  });

  $("export-btn").addEventListener("click", function () {
    showError("review-error", "");
    postJson("/api/export", collectInvoice()).then(function (response) {
      if (!response.ok) { return readJson(response); }
      return response.blob().then(function (blob) {
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url; a.download = "invoice.csv";
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      });
    }).catch(function (err) { showError("review-error", networkMessage(err)); });
  });

  // ---------- validation results ----------
  var ICON = { Valid: "\u2713 ", Warning: "! ", Error: "\u2715 " };   // icon + word: not colour alone

  function renderValidation(report) {
    var overall = $("overall");
    overall.textContent = "Overall: " + report.overall;
    overall.className = "status " + report.overall.toLowerCase();

    var body = $("results-body");
    body.textContent = "";
    report.checks.forEach(function (c) {
      var tr = makeEl("tr", c.status.toLowerCase());
      var statusCell = document.createElement("td");
      statusCell.appendChild(makeEl("span", "status " + c.status.toLowerCase(), ICON[c.status] + c.status));
      tr.appendChild(statusCell);
      tr.appendChild(makeEl("td", "", c.check));
      tr.appendChild(makeEl("td", "num", fmt(c.expected)));
      tr.appendChild(makeEl("td", "num", fmt(c.actual)));
      tr.appendChild(makeEl("td", "num", c.difference === null ? "\u2014" : (c.difference > 0 ? "+" : "") + c.difference.toFixed(2)));
      tr.appendChild(makeEl("td", "", c.message));
      body.appendChild(tr);
    });

    var list = $("skipped-list");
    list.textContent = "";
    report.skipped.forEach(function (note) { list.appendChild(makeEl("li", "", note)); });
    show($("skipped"), report.skipped.length > 0);
  }

  // ---------- back to upload ----------
  $("back-btn").addEventListener("click", function () {
    selectedFile = null;
    $("file-input").value = "";
    $("text-input").value = "";
    show($("file-name"), false);
    showError("upload-error", "");
    show($("review-view"), false);
    show($("upload-view"), true);
  });
})();
