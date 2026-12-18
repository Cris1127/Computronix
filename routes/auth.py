from fastapi import APIRouter
from fastapi import Form
from sqlalchemy.orm import Session

from database import SessionLocal
from models import Usuario

router = APIRouter()


@router.post("/login")
def login(
    correo: str = Form(...),
    password: str = Form(...)
):

    db: Session = SessionLocal()

    usuario = db.query(Usuario).filter(
        Usuario.correo == correo
    ).first()

    if not usuario:

        return {
            "error": "Usuario no encontrado"
        }

    if usuario.contrasena_hash != password:

        return {
            "error": "Contraseña incorrecta"
        }

    return {
        "mensaje": "Login correcto",
        "usuario": usuario.nombre,
        "rol": usuario.rol,
        "sucursal": usuario.id_sucursal
    }