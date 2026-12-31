"""Each mark of drupal_bad_code and php_bad_code on the code that writes it, and on no near miss."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant

MODULE = "web/modules/custom/shop/"
IMPORTS = """<?php
namespace Drupal\\shop;
use Drupal\\Component\\Utility\\Html;
use Drupal\\Component\\Utility\\Html as Escaper;
use Drupal\\Core\\Database\\Connection;
use Drupal\\Core\\Link;
use Drupal\\Core\\Render\\Markup;
use Drupal\\Core\\Routing\\BcRoute;
use Drupal\\Core\\StringTranslation\\TranslatableMarkup;
use Other\\Markup as OtherMarkup;
use Symfony\\Component\\Routing\\Route;
"""


def _marked(root: Path, files: dict[str, str], *kinds: str) -> set[tuple[str, str]]:
    """The name of each marked thing with its pattern, for the kinds given."""
    plant(root, {MODULE + "shop.info.yml": "name: Shop\ntype: module\n"}
          | {MODULE + name: body for name, body in files.items()})
    pin(root, "php_basic@0.5.2", "drupal_basic@0.6.2", "drupal_bad_code@0.1.1",
        "php_bad_code@0.1.1")
    document = mapped(root)
    return {
        (start.rsplit("::", 1)[1].rsplit("/", 1)[-1], end.split("::", 1)[1])
        for kind in kinds
        for _, start, end in edges(document, kind)
    }


def _class(*methods: str) -> str:
    return IMPORTS + "class Page {\n" + "\n".join(methods) + "\n}\n"


def test_run_time_markup_and_not_a_literal_or_a_listed_producer(tmp_path: Path) -> None:
    marked = _marked(tmp_path, {"src/Page.php": _class(
        "protected TranslatableMarkup $heading;",
        "function variable($x) { return ['#markup' => '<p>' . $x . '</p>']; }",
        "function item($a) { return ['#markup' => $a['x'] ?? 'none']; }",
        "function text($x) { return ['#markup' => \"<p>$x</p>\"]; }",
        "function call() { return ['#markup' => $this->build()]; }",
        "function assigned($x) { $b['#markup'] = $x; return $b; }",
        "function either($x) { return ['#markup' => $x ? 'a' : $x]; }",
        "function second($x) { $v = 'a'; $v = $x->label(); return ['#markup' => $v]; }",
        "function appended($x) { $v = 'a'; $v .= $x; return ['#markup' => $v]; }",
        "function created($x) { return Markup::create('<p>' . $x); }",
        "function other($x) { return ['#markup' => OtherMarkup::create($x)]; }",
        "function ok_literal() { return ['#markup' => '<p>a</p>' . \"b\\n\"]; }",
        "function ok_error($j) { return ['#markup' => '<p>' . $this->t('Stopped: @error',"
        " ['@error' => $j['error']]) . '</p>']; }",
        "function ok_t($e) { return ['#markup' => t('a @e', ['@e' => $e])]; }",
        "function ok_object($e) { return ['#markup' => new TranslatableMarkup('@e',"
        " ['@e' => $e])]; }",
        "function ok_alias($e) { return ['#markup' => Escaper::escape($e)]; }",
        "function ok_link($u) { $l = Link::fromTextAndUrl(t('a'), $u)->toString();"
        " return ['#markup' => '<p>' . $l . '</p>']; }",
        "function ok_local($c) { $v = $c ? $this->t('a') : $this->t('b'); $v .= '<br>';"
        " return ['#markup' => $v]; }",
        "function ok_typed(TranslatableMarkup $a, int $n) { return ['#markup' => $a . $n]; }",
        "function ok_property() { return ['#markup' => $this->heading]; }",
        "function ok_number($xs) { return ['#markup' => count($xs) . (int) $xs['a']]; }",
        "function ok_created($e) { return ['#markup' => Markup::create(Html::escape($e))]; }",
        "function ok_plain($x) { return ['#plain_text' => $x]; }",
    )}, "uses_bad_practice")
    in_markup = {"variable", "item", "text", "call", "assigned", "either", "second", "appended",
                 "other"}
    assert marked == {(name, "run-time value in #markup") for name in in_markup} | {
        ("created", "run-time value in Markup::create()")}


def test_schema_change_on_the_connection_only(tmp_path: Path) -> None:
    marked = _marked(tmp_path, {"src/Page.php": _class(
        "protected $db; protected \\PDO $pdo;",
        "function __construct(Connection $db, \\PDO $pdo) { $this->db = $db; $this->pdo = $pdo; }",
        "function call() { \\Drupal::database()->query('ALTER TABLE {x} ADD INDEX i (a)'); }",
        "function local() { $d = \\Drupal::database(); $d->query(\"truncate table {x}\"); }",
        "function given(Connection $c) { $c->query('DROP TABLE {x}'); }",
        "function held() { $this->db->query('RENAME TABLE a TO b'); }",
        "function ok_pdo() { $this->pdo->query('ALTER TABLE a ADD b int'); }",
        "function ok_unknown($c) { $c->query('ALTER TABLE a ADD b int'); }",
        "function ok_select() { \\Drupal::database()->query('SELECT a FROM {x}'); }",
    )}, "uses_bad_practice")
    assert marked == {(name, "schema change in a raw query()")
                      for name in ("call", "local", "given", "held")}


def test_request_values_and_not_the_command_line(tmp_path: Path) -> None:
    marked = _marked(tmp_path, {"src/Page.php": _class(
        "function cookie() { return $_COOKIE['x']; }",
        "function referer() { return $_SERVER['HTTP_REFERER']; }",
        "function ok_arguments() { return $_SERVER['argv'][0]; }",
        "function ok_key($k) { return $_SERVER[$k]; }",
    )}, "uses_bad_practice")
    assert marked == {("cookie", "request superglobal $_COOKIE"),
                      ("referer", "request value in $_SERVER")}


def test_unserialize_with_no_allowed_classes_written(tmp_path: Path) -> None:
    marked = _marked(tmp_path, {"src/Page.php": _class(
        "function one($t) { return unserialize($t); }",
        "function depth($t) { return \\unserialize($t, ['max_depth' => 3]); }",
        "function ok_none($t) { return unserialize($t, ['allowed_classes' => FALSE]); }",
        "function ok_options($t, $o) { return unserialize($t, $o); }",
        "function ok_copy($t) { return unserialize(serialize($t)); }",
        "function ok_method($t) { return $this->unserialize($t); }",
    )}, "php_uses_bad_practice")
    assert marked == {(name, "unserialize() without allowed_classes") for name in ("one", "depth")}


def test_deprecated_names_and_not_the_projects_own(tmp_path: Path) -> None:
    marked = _marked(tmp_path, {
        "src/Page.php": _class(
            "function bc($r) { return $r instanceof BcRoute; }",
            "function ok_route($r) { return $r instanceof Route; }",
            "function warning() { return ['severity' => \\REQUIREMENT_WARNING]; }",
            "const REQUIREMENT_OK = 0;",
            "function ok_own() { return [self::REQUIREMENT_OK, 'REQUIREMENT_OK']; }",
        ),
        "src/Own.php": "<?php\nnamespace Drupal\\shop;\nuse const Other\\REQUIREMENT_INFO;\n"
        "const REQUIREMENT_ERROR = 5;\nclass Own {\n"
        "function ok_own() { return [REQUIREMENT_INFO, REQUIREMENT_ERROR]; }\n"
        "function bare() { return REQUIREMENT_OK; }\n}\n",
    }, "uses_deprecated")
    assert marked == {("bc", "class Drupal\\Core\\Routing\\BcRoute"),
                      ("warning", "constant REQUIREMENT_WARNING"),
                      ("bare", "constant REQUIREMENT_OK")}


def test_rest_create_link_relation_as_a_key(tmp_path: Path) -> None:
    link = "https://www.drupal.org/link-relations/create"

    def resource(name: str, doc: str, attribute: str = "") -> dict[str, str]:
        return {f"src/{name}.php": "<?php\nnamespace Drupal\\shop;\n"
                "use Drupal\\rest\\Attribute\\RestResource;\nuse Other\\Resource;\n"
                f"/**\n{doc} */\n{attribute}class {name} {{}}\n"}

    marked = _marked(
        tmp_path,
        resource("Old", f' * @RestResource (\n *   uri_paths = {{\n *     "{link}" = "/x"\n'
                        ' *   }\n * )\n')
        | resource("New", f' * See {link}.\n *\n * @RestResource(\n *   uri_paths = {{\n'
                          ' *     "create" = "/x"\n *   }\n * )\n')
        | resource("Other", f' * @Other(\n *   uri_paths = {{"{link}" = "/x"}}\n * )\n')
        | resource("Attr", " * X.\n", f"#[RestResource(uri_paths: ['{link}' => '/x'])]\n")
        | resource("Else", " * X.\n", f"#[Resource(uri_paths: ['{link}' => '/x'])]\n"),
        "uses_deprecated")
    assert {name for name, pattern in marked if pattern.startswith("REST ")} == {
        "Drupal\\shop\\Old", "Drupal\\shop\\Attr"}


def test_jquery_once_and_not_cores_once(tmp_path: Path) -> None:
    marked = _marked(tmp_path, {
        "shop.libraries.yml": "old:\n  dependencies:\n    - core/jquery.once\n"
        "new:\n  dependencies:\n    - core/once\n",
        "js/old.js": "jQuery(context).find('.a').once('a').on('click', f);\n",
        "js/new.js": "// $('.a').once('a')\nonce('a', '.a', context);\nemitter.once('end', f);\n"
        "$('.a').each(function () { stream.once('x', f); });\n",
    }, "uses_deprecated")
    assert marked == {("old", "library core/jquery.once"), ("old.js", "jQuery .once()")}


def test_raw_placeholder_token(tmp_path: Path) -> None:
    marked = _marked(tmp_path, {
        "templates/html.html.twig": '<head-placeholder token="{{ placeholder_token|raw }}">\n',
        "templates/page.html.twig": "{# {{ placeholder_token|raw }} #}\n"
        '<head-placeholder token="{{ placeholder_token }}">\n{{ page|raw }}\n',
    }, "uses_old_pattern")
    assert marked == {("html.html.twig", "placeholder_token with the raw filter")}
