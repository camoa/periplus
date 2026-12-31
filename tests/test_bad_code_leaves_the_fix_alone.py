"""No bad-practice mark on code that writes the fix the mark recommends."""

from pathlib import Path

from test_demo_a_support import edges, mapped, pin, plant


def _marked(root: Path, kind: str) -> set[tuple[str, str]]:
    return {
        (start.rsplit("::", 1)[1].rsplit(".", 1)[-1], end.split("::", 1)[1])
        for _, start, end in edges(mapped(root), kind)
    }


def test_php_extract_with_a_flag_that_overwrites_nothing(tmp_path: Path) -> None:
    plant(tmp_path, {"src/a.php": "<?php\nfunction bad($a) { extract($a); }\n"
                     "function good($a) { extract($a, EXTR_SKIP); }\n"})
    pin(tmp_path, "php_basic@0.5.2", "php_bad_code@0.1.1")
    assert _marked(tmp_path, "php_uses_bad_practice") == {("bad", "extract()")}


def test_python_except_that_raises_again_and_a_loader_no_rule_knows(tmp_path: Path) -> None:
    plant(tmp_path, {"a.py": "import yaml\n\n\ndef bad():\n    try:\n        run()\n"
                     "    except:\n        pass\n\n\ndef good():\n    try:\n        run()\n"
                     "    except:\n        undo()\n        raise\n\n\n"
                     "def load(f, L):\n    yaml.load(f, L)\n\n\ndef unsafe(f):\n"
                     "    yaml.load(open(f, 'r'))\n    yaml.load(f, Loader=yaml.SafeLoader)\n"})
    pin(tmp_path, "python_basic@0.1.3", "python_bad_code@0.1.1")
    marked = _marked(tmp_path, "py_uses_bad_practice")
    assert {name for name, _ in marked} == {"bad", "unsafe"}


def test_go_tls_literal_that_verifies_by_itself(tmp_path: Path) -> None:
    plant(tmp_path, {
        "go.mod": "module example.com/shop\n\ngo 1.22\n",
        "main.go": "package main\n\nimport \"crypto/tls\"\n\n"
        "func Bad() *tls.Config {\n\treturn &tls.Config{InsecureSkipVerify: true}\n}\n\n"
        "func Good() *tls.Config {\n\treturn &tls.Config{\n\t\tInsecureSkipVerify: true,\n"
        "\t\tVerifyConnection: check,\n\t}\n}\n",
        ".periplus/settings.yml": "periplus_version: 0\npacks:\n  - go_basic@0.1.2\n"
        "  - go_bad_code@0.1.1\nvalues: {go_module: example.com/shop}\n",
    })
    assert {name for name, _ in _marked(tmp_path, "go_uses_bad_practice")} == {"Bad"}


def test_drupal_static_call_in_a_static_method(tmp_path: Path) -> None:
    base = "web/modules/custom/shop/"
    plant(tmp_path, {
        base + "shop.info.yml": "name: Shop\ntype: module\n",
        base + "src/Page.php": "<?php\nnamespace Drupal\\shop;\n"
        "use Symfony\\Component\\DependencyInjection\\ContainerInterface;\nclass Page {\n"
        "  public static function create(ContainerInterface $c) { return new static(); }\n"
        "  public function show() { \\Drupal::service('x.y'); }\n"
        "  public static function ajax() { \\Drupal::service('x.y'); }\n}\n",
    })
    pin(tmp_path, "yaml_basic@0.1.0", "php_basic@0.5.2", "twig_basic@0.1.0",
        "drupal_basic@0.6.2", "drupal_bad_code@0.1.1")
    assert {name for name, _ in _marked(tmp_path, "uses_bad_practice")} == {"show"}
