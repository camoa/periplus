"""What counts as a path a script requests, and what counts as a request."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant

SCRIPT = """\
(function ($, Drupal) {
  url += '/1+2+3';
  Settings.url = '/not/a/sink';
  const label = Drupal.url(name);
  Drupal.url('built/path');
  fetch('/a', {});
  $.ajax({
    data: { url: '/nested' },
    url: '/b',
    success: function () { $.ajax({ url: '/c' }); },
  });
  Drupal.ajax({ url: '/d' }).execute();
  window.location.href = '/e';
  location.assign(`/f/${id}`);
  $('#x').load('/g');
  fetch('/part/' + id);
  function send() {
    const endpoint = '/h';
    return fetch(endpoint);
  }
  function other() {
    let endpoint = '/no';
    endpoint = '/no2';
    return fetch(endpoint);
  }
  function xhr() {
    const req = new XMLHttpRequest();
    req.open('GET', '/i');
    box.open('GET', '/no3');
  }
  // fetch('/commented');
})(jQuery, Drupal);
"""


def test_a_path_edge_needs_the_whole_text_at_a_listed_request_or_navigation(
    tmp_path: Path,
) -> None:
    plant(tmp_path, {
        "web/modules/custom/shop/shop.info.yml": "name: Shop\ntype: module\n",
        "web/modules/custom/shop/js/a.js": SCRIPT,
    })
    pin(tmp_path, "yaml_basic@0.1.0", "php_basic@0.5.2", "twig_basic@0.1.0", "js_basic@0.0.4",
        "drupal_basic@0.6.2", "drupal_js_basic@0.3.1")
    document = mapped(tmp_path)
    lines = {
        e["to"].split("::")[1]: [place["line"] for place in e["locations"]]
        for e in document["edges"] if e["kind"] == "script_links_to_path"
    }
    assert lines == {
        "/built/path": [5], "/a": [6], "/b": [9], "/c": [10], "/d": [12], "/e": [13],
        "/f/${id}": [14], "/g": [15], "/h": [18], "/i": [28],
    }
    assert {to for _, _, to in edges(document, "script_requests_url")} == {
        "js.url_call::web/modules/custom/shop/js/a.js|fetch"
    }
