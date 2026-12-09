from calibre.customize import InterfaceActionBase


class BookpressPlugin(InterfaceActionBase):
    name = "Bookpress"
    description = "Compress selected PDF and EPUB books, then export copies or replace library formats with backups."
    supported_platforms = ["windows", "osx", "linux"]
    author = "Bookpress contributors"
    version = (0, 2, 0)
    minimum_calibre_version = (8, 0, 0)
    actual_plugin = "calibre_plugins.bookpress.ui:BookpressAction"
