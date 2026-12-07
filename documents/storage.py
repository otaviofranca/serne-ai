"""Armazenamento privado dos PDFs (RF-002 / RF-TEC-002).

Os arquivos ficam em settings.PRIVATE_STORAGE_ROOT, que NÃO é servido por
nenhuma URL pública. A única forma de baixar um PDF é pela view
documents.views.document_file, que confere se o usuário é o dono.
"""
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.functional import cached_property


class PrivateStorage(FileSystemStorage):
    @cached_property
    def base_location(self):
        # Lido de forma "preguiçosa" para que testes possam trocar o diretório
        return self._value_or_setting(self._location, settings.PRIVATE_STORAGE_ROOT)

    @property
    def base_url(self):
        return None  # sem URL pública

    def _clear_cached_properties(self, setting, **kwargs):
        super()._clear_cached_properties(setting, **kwargs)
        if setting == "PRIVATE_STORAGE_ROOT":
            self.__dict__.pop("base_location", None)
            self.__dict__.pop("location", None)


private_storage = PrivateStorage()
