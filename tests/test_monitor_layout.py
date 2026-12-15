import unittest
from html.parser import HTMLParser

from app import app


class Tree(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.stack = []
        self.ids = {}
        self.duplicates = []
        self.nodes = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "parent": self.stack[-1] if self.stack else None, "text": ""}
        self.nodes.append(node)
        identifier = node["attrs"].get("id")
        if identifier:
            if identifier in self.ids:
                self.duplicates.append(identifier)
            self.ids[identifier] = node
        if tag not in {"input", "img", "meta", "link", "br", "hr", "source", "area", "base", "wbr", "embed", "col", "param", "track"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                self.stack = self.stack[:index]
                break

    def handle_data(self, data):
        for node in self.stack:
            node["text"] += data

    def within(self, identifier, ancestor):
        node = self.ids[identifier]["parent"]
        while node:
            if node["attrs"].get("id") == ancestor:
                return True
            node = node["parent"]
        return False


class MonitorLayoutTests(unittest.TestCase):
    def setUp(self):
        client = app.test_client()
        with client.session_transaction() as session:
            session["hp_user"] = "test"; session["hp_role"] = "administrador"
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.tree = Tree(response.get_data(as_text=True))

    def test_gps_separation_does_not_reparent_other_modules(self):
        self.assertTrue(self.tree.within("monitorPanel", "vistaMonitor"))
        self.assertTrue(self.tree.within("mapShell", "vistaMonitor"))
        self.assertTrue(self.tree.within("routeShell", "vistaKilometraje"))
        self.assertTrue(self.tree.within("recRate", "routeShell"))
        self.assertTrue(self.tree.within("recFollow", "routeShell"))
        self.assertTrue(self.tree.within("tracksolidPanel", "vistaTracksolid"))
        self.assertTrue(self.tree.within("tracksolidFullscreen", "tracksolidPanel"))
        self.assertNotIn("gpsWorkspace", self.tree.ids)
        self.assertEqual(self.tree.duplicates, [])

    def test_selected_unit_retains_original_map_card_and_controls(self):
        self.assertTrue(self.tree.within("unitMapCard", "mapShell"))
        self.assertTrue(self.tree.within("unitDetails", "unitMapCard"))
        self.assertTrue(self.tree.within("monitorRefreshInterval", "mapShell"))
        self.assertTrue(self.tree.within("recFullscreen", "routeShell"))
        self.assertNotIn("showSelectedOnMap", self.tree.ids)
        self.assertNotIn("recMapFullscreen", self.tree.ids)

    def test_settings_moves_next_to_theme_without_changing_its_action(self):
        settings = self.tree.ids["settingsMenu"]
        self.assertIs(settings["parent"], self.tree.ids["hpTheme"]["parent"])
        self.assertTrue(self.tree.within("btnFlotas", "settingsMenu"))
        self.assertIn("mostrarVista('flotas')", self.tree.ids["btnFlotas"]["attrs"]["onclick"])
        summary = next(node for node in self.tree.nodes if node["tag"] == "summary" and node["parent"] is settings)
        self.assertEqual(summary["text"].strip(), "")
        self.assertEqual(summary["attrs"]["aria-label"], "Configuración")



if __name__ == "__main__":
    unittest.main()
