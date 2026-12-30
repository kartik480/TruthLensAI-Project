// Read-only demo: nothing a visitor enters or selects is sent anywhere.
const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send
XMLHttpRequest.prototype.open = function (method, url, ...rest) {
  this.readOnly = !/^get$/i.test(method)
  return this.readOnly ? open.call(this, 'GET', '/readonly.json', true) : open.call(this, method, url, ...rest)
}
XMLHttpRequest.prototype.send = function (body) { return send.call(this, this.readOnly ? null : body) }
