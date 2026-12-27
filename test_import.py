import unittest
from unittest.mock import Mock, patch
import CaptionStudio as cs


class ImportTest(unittest.TestCase):
    def folder(self, name, children=None, clips=None):
        return Mock(GetName=Mock(return_value=name),
                    GetSubFolderList=Mock(return_value=children or []),
                    GetClipList=Mock(return_value=clips or []))

    def exercise(self, destination, selected_root=False, nested=False):
        root = self.folder('Master')
        selected = root if selected_root else self.folder('timeline')
        if nested:
            selected = self.folder('Snap Captions')
        unrelated = self.folder('footage')
        root.GetSubFolderList.return_value = [unrelated] + ([] if selected_root else [selected])
        old = Mock(GetUniqueId=Mock(return_value='old'), GetClipProperty=Mock(return_value='Fusion Title'))
        selected.GetSubFolderList.return_value.append(self.folder('Snap Captions', clips=[old]))
        fresh = Mock(GetUniqueId=Mock(return_value='new'), GetClipProperty=Mock(return_value='Fusion Title'))
        pool = Mock(GetRootFolder=Mock(return_value=root), GetCurrentFolder=Mock(return_value=selected))
        def imported(path):
            target = root if destination == 'root' else selected
            target.GetSubFolderList.return_value.append(self.folder('Snap Captions', clips=[fresh]))
            return True
        pool.ImportFolderFromFile.side_effect = imported
        with patch.object(cs, 'api_call', side_effect=lambda stage, fn, *args: fn(*args)):
            self.assertIs(cs.import_style(pool, '/styles/SC-1-Kinetic Pop In.drb'), fresh)
        unrelated.GetClipList.assert_not_called()
        unrelated.GetSubFolderList.assert_not_called()

    def test_selected_subfolder_import(self):
        self.exercise('selected')

    def test_root_selected_deduplicates_discovery(self):
        self.exercise('root', selected_root=True)

    def test_root_import_while_subfolder_selected(self):
        self.exercise('root')

    def test_nested_snap_import_deduplicates_discovery(self):
        self.exercise('selected', nested=True)
