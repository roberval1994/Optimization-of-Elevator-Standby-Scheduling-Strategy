"""Compatibilidade de hashlib para ambientes com OpenSSL em modo FIPS.

Em alguns ambientes corporativos (bancos, por ex.), o OpenSSL roda em modo
FIPS e desabilita o MD5. Nessas builds, chamar hashlib.md5(..., usedforsecurity=
False) levanta:

    usedforsecurity is an invalid keyword for openssl_md5

O reportlab usa md5 internamente (apenas para identificar recursos no PDF, NAO
para seguranca) e quebra ao gerar o documento.

Este modulo aplica um "shim": substitui hashlib.md5 por uma versao que funciona
nesse ambiente, tentando, em ordem:
  1) o md5 nativo, descartando o argumento usedforsecurity se ele nao for aceito;
  2) se ate isso falhar (md5 totalmente bloqueado pelo FIPS), uma implementacao
     em Python puro do MD5 (_md5 da stdlib ou um fallback), que nao passa pelo
     OpenSSL.

O md5 aqui NAO tem papel de seguranca; serve so para gerar identificadores
internos do PDF, entao a substituicao e segura.

Uso: chame apply() UMA vez antes de importar/usar o reportlab.
"""

from __future__ import annotations

import hashlib

_applied = False


def apply():
    global _applied
    if _applied:
        return
    _applied = True

    original_md5 = hashlib.md5

    # (1) o ambiente aceita usedforsecurity? se sim, nada a fazer.
    try:
        original_md5(b"", usedforsecurity=False)
        return
    except TypeError:
        # build antiga: nao conhece o argumento -> so descartar o kwarg
        def md5_drop_kwarg(data=b"", **kwargs):
            return original_md5(data)
        hashlib.md5 = md5_drop_kwarg
        return
    except (ValueError, Exception):  # noqa: BLE001
        # FIPS bloqueou o md5 do OpenSSL -> usar implementacao fora do OpenSSL
        pass

    md5_impl = _pure_python_md5_factory()

    def md5_safe(data=b"", **kwargs):          # ignora usedforsecurity
        return md5_impl(data)

    hashlib.md5 = md5_safe


def _pure_python_md5_factory():
    """Devolve um construtor de md5 que nao depende do OpenSSL."""
    # a stdlib traz uma implementacao em C puro (nao-OpenSSL) em _md5
    try:
        import _md5
        return _md5.md5
    except Exception:  # noqa: BLE001
        pass
    # ultimo recurso: usar hashlib.new que, em algumas builds, resolve para
    # um provedor diferente do openssl.
    def _via_new(data=b""):
        return hashlib.new("md5", data)
    try:
        _via_new(b"")
        return _via_new
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "Nao foi possivel obter um md5 funcional neste ambiente FIPS. "
            "Gere o relatorio em CSV (sem PDF), ou peca a TI uma build do "
            "Python/reportlab compativel.") from exc
