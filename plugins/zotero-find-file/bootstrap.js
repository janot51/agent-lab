var ENDPOINT = "/agent-lab/find-file";

function FindFileEndpoint() {}

FindFileEndpoint.prototype = {
  supportedMethods: ["GET", "POST"],
  supportedDataTypes: ["application/json"],
  permitBookmarklet: false,

  init: function (arg, sendResponseCallback) {
    var run = findFile(arg);
    if (typeof sendResponseCallback === "function") {
      run.then(function (response) {
        sendResponseCallback(response[0], response[1], response[2]);
      }).catch(function (err) {
        sendResponseCallback(500, "application/json", JSON.stringify({
          ok: false,
          error: String(err && err.message ? err.message : err)
        }));
      });
      return;
    }
    return run;
  }
};

function jsonResponse(code, payload) {
  return [code, "application/json", JSON.stringify(payload)];
}

function requestOf(arg) {
  if (arg && typeof arg === "object" && arg.method) {
    return arg;
  }
  return { method: "POST", data: arg, headers: {} };
}

function itemDoi(item) {
  var doi = "";
  try {
    doi = item.getField("DOI") || "";
  } catch (err) {
    doi = "";
  }
  if (!doi && item.getExtraField) {
    try {
      doi = item.getExtraField("DOI") || "";
    } catch (err2) {
      doi = "";
    }
  }
  return String(doi || "").trim();
}

function existingFile(item) {
  var types = Zotero.Attachments.FIND_AVAILABLE_FILE_TYPES || ["application/pdf"];
  var ids = item.getAttachments();
  for (var i = 0; i < ids.length; i++) {
    var att = Zotero.Items.get(ids[i]);
    if (!att || att.deleted) {
      continue;
    }
    var contentType = att.attachmentContentType || "";
    if (types.indexOf(contentType) !== -1) {
      return att;
    }
  }
  return null;
}

function attachmentPayload(item, att, extra) {
  var title = "";
  try {
    title = att.getField("title") || "";
  } catch (err) {
    title = "";
  }
  var payload = {
    ok: true,
    key: item.key,
    attachmentKey: att.key,
    title: title,
    doi: itemDoi(item)
  };
  for (var name in extra) {
    payload[name] = extra[name];
  }
  return payload;
}

async function findFile(arg) {
  var request = requestOf(arg);
  var body = request.data;
  if (typeof body === "string" && body) {
    try {
      body = JSON.parse(body);
    } catch (err) {
      return jsonResponse(400, { ok: false, error: "json illisible" });
    }
  }
  if (request.method === "GET" || (body && body.ping === true)) {
    return jsonResponse(200, { ok: true, ready: true });
  }
  var key = body && typeof body.key === "string" ? body.key.trim().toUpperCase() : "";
  if (!/^[A-Z0-9]{8}$/.test(key)) {
    return jsonResponse(400, { ok: false, error: "clé d'item invalide" });
  }
  var item = await Zotero.Items.getByLibraryAndKeyAsync(
    Zotero.Libraries.userLibraryID,
    key
  );
  if (!item || item.deleted) {
    return jsonResponse(404, { ok: false, error: "fiche introuvable" });
  }
  if (!item.isRegularItem()) {
    return jsonResponse(400, { ok: false, error: "pas une fiche" });
  }
  var doi = itemDoi(item);
  var url = "";
  try {
    url = String(item.getField("url") || "").trim();
  } catch (err) {
    url = "";
  }
  if (!doi && !url) {
    return jsonResponse(400, { ok: false, error: "ni DOI ni URL" });
  }
  var present = existingFile(item);
  if (present) {
    return jsonResponse(200, attachmentPayload(item, present, { already: true }));
  }
  var finder = Zotero.Attachments.addAvailableFile || Zotero.Attachments.addAvailablePDF;
  if (!finder) {
    return jsonResponse(500, { ok: false, error: "Find Available PDF absent" });
  }
  var attachment = await finder.call(Zotero.Attachments, item);
  if (!attachment) {
    return jsonResponse(200, {
      ok: false,
      found: false,
      key: item.key,
      doi: doi,
      error: "aucun PDF"
    });
  }
  return jsonResponse(200, attachmentPayload(item, attachment, { found: true }));
}

function startup() {
  Zotero.Server.Endpoints[ENDPOINT] = FindFileEndpoint;
}

function shutdown() {
  delete Zotero.Server.Endpoints[ENDPOINT];
}

function install() {}

function uninstall() {}
