import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash

from backend.modelos import Perfil, Token


bearer = OAuth2PasswordBearer(tokenUrl="token")


def sin_credenciales() -> HTTPException:
    return HTTPException(401, "Credenciales ausentes o inválidas.", headers={"WWW-Authenticate": "Bearer"})


class Autenticacion:
    def __init__(self, demo: bool):
        clave = os.getenv("MAPA_CLAVE_JWT")
        estudiante = os.getenv("MAPA_CLAVE_ESTUDIANTE")
        mantenimiento = os.getenv("MAPA_CLAVE_MANTENIMIENTO")
        if not demo and (not clave or len(clave) < 32 or not estudiante or not mantenimiento):
            raise RuntimeError("Configura MAPA_CLAVE_JWT (32 caracteres o más) y las dos claves de usuario.")
        self.clave = clave or secrets.token_urlsafe(48)
        self.hash = PasswordHash.recommended()
        self.perfiles = {
            "estudiante": Perfil(usuario="estudiante", rol="estudiante"),
            "mantenimiento": Perfil(usuario="mantenimiento", rol="mantenimiento"),
        }
        self.claves = {
            "estudiante": self.hash.hash(estudiante or "estudiante-demo"),
            "mantenimiento": self.hash.hash(mantenimiento or "mantenimiento-demo"),
        }
        self.hash_auxiliar = self.hash.hash(secrets.token_urlsafe())

    def iniciar_sesion(self, usuario: str, clave: str) -> Token:
        coincidencia = self.hash.verify(clave, self.claves.get(usuario, self.hash_auxiliar))
        if not coincidencia or usuario not in self.perfiles:
            raise sin_credenciales()
        ahora = datetime.now(UTC)
        token = jwt.encode(
            {"sub": usuario, "iat": ahora, "exp": ahora + timedelta(minutes=60)},
            self.clave,
            algorithm="HS256",
        )
        return Token(access_token=token)

    def identificar(self, token: str) -> Perfil:
        try:
            datos = jwt.decode(
                token, self.clave, algorithms=["HS256"], options={"require": ["sub", "iat", "exp"]}
            )
            return self.perfiles[datos["sub"]]
        except (jwt.InvalidTokenError, KeyError):
            raise sin_credenciales() from None


def usuario_actual(request: Request, token: Annotated[str, Depends(bearer)]) -> Perfil:
    return request.app.state.autenticacion.identificar(token)


Usuario = Annotated[Perfil, Depends(usuario_actual)]


def exigir_mantenimiento(perfil: Usuario) -> Perfil:
    if perfil.rol != "mantenimiento":
        raise HTTPException(403, "Esta operación requiere el rol de mantenimiento.")
    return perfil


Operador = Annotated[Perfil, Depends(exigir_mantenimiento)]
