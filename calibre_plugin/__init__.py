from calibre.customize import InterfaceActionBase


class BookpressPlugin(InterfaceActionBase):
    name = "Bookpress"
    description = "Compress selected PDF and EPUB books and export smaller copies."
    supported_platforms = ["windows", "osx", "linux"]
    author = "Bookpress contributors"
    version = (0, 1, 1)
    minimum_calibre_version = (8, 0, 0)
    actual_plugin = "calibre_plugins.bookpress.ui:BookpressAction"
