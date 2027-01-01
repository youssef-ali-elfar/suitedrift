"""Static JavaScript and TypeScript dependency selection."""
from contextlib import chdir
from pathlib import Path
import tempfile
import unittest

from suitedrift_js import recommend


class JavaScriptSelection(unittest.TestCase):
    def select(self, sources, changed):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            for name, source in sources.items():
                path = Path(name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8")
            return recommend(sources, [changed])

    def assert_chain(self, sources, *chain):
        result = self.select(sources, chain[-1])
        self.assertFalse(result["full_suite"], result["reasons"])
        self.assertEqual(result["tests"], {chain[0]: list(chain)})

    def test_typescript_transitive(self):
        self.assert_chain({
            "tests/api.test.ts": "import { value } from '../src/api';",
            "src/api.ts": "import { value } from './data'; export { value };",
            "src/data.ts": "export const value: number = 1;",
        }, "tests/api.test.ts", "src/api.ts", "src/data.ts")

    def test_jsx_index(self):
        self.assert_chain({
            "view.spec.jsx": "import Card from './card';",
            "card/index.jsx": "export default () => <div />;",
        }, "view.spec.jsx", "card/index.jsx")

    def test_commonjs_require(self):
        self.assert_chain({
            "app.test.js": "const api = require('./api.js');",
            "api.js": "module.exports = {};",
        }, "app.test.js", "api.js")

    def test_commonjs_require_with_space_in_filename(self):
        self.assert_chain({
            "price.test.js": 'const calc = require("./price calculator.js");',
            "price calculator.js": "module.exports = { total: () => 0 };",
        }, "price.test.js", "price calculator.js")

    def test_compiled_js_extension_resolves_to_typescript(self):
        self.assert_chain({
            "api.test.ts": "import { value } from './data.js';",
            "data.ts": "export const value = 1;",
        }, "api.test.ts", "data.ts")

    def test_dynamic_import_requires_full_suite(self):
        result = self.select({
            "app.test.js": "import './app.js';",
            "app.js": "export const load = name => import(name);",
        }, "app.js")
        self.assertTrue(result["full_suite"])
        self.assertTrue(result["reasons"])

    def test_cycle(self):
        self.assert_chain({
            "app.test.js": "import './a';",
            "a.js": "import './b';",
            "b.js": "import './a'; import './data';",
            "data.js": "export const n = 4;",
        }, "app.test.js", "a.js", "b.js", "data.js")

    def test_partial_analysis_preserves_known_links(self):
        result = self.select({
            "price.test.ts": "import(name); import './price'; const message = `value ${x}`;",
            "price.ts": "export const x = 1;",
        }, "price.ts")
        self.assertTrue(result["full_suite"])
        self.assertEqual(result["tests"], {"price.test.ts": ["price.test.ts", "price.ts"]})

    def test_comments_and_strings_do_not_add_dependencies(self):
        self.assert_chain({
            "real.test.js": "import './api.js';",
            "other.test.js": """
                // import './api.js';
                /* require('./api.js'); */
                const sample = "import './api.js';";
                const example = 'require("./api.js")';
            """,
            "api.js": "export const n = 1;",
        }, "real.test.js", "api.js")

    def test_explicit_node_module_extensions(self):
        for output, source in [("mjs", "mts"), ("cjs", "cts"), ("jsx", "tsx")]:
            with self.subTest(source=source):
                self.assert_chain({
                    f"api.test.{source}": f"import './item.{output}';",
                    f"item.{source}": "export const n = 1;",
                }, f"api.test.{source}", f"item.{source}")
