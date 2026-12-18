from fastapi import FastAPI
from fastapi import Request
from fastapi import Form

import os

from fastapi.responses import FileResponse

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm

from fastapi.responses import HTMLResponse
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from fastapi.templating import Jinja2Templates

from sqlalchemy.orm import Session
from sqlalchemy import text

from starlette.middleware.sessions import SessionMiddleware

from database import SessionLocal

from models import Usuario
from models import Ticket
from models import InventarioRepuesto

from routes.auth import router as auth_router


app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")

app.add_middleware(
    SessionMiddleware,
    secret_key="computronix_clave_segura_2026"
)

app.include_router(auth_router)

templates = Jinja2Templates(directory="templates")

def obtener_usuario_actual(request: Request):

    id_usuario = request.session.get("id_usuario")

    if not id_usuario:
        return None

    db = SessionLocal()

    usuario = db.query(Usuario).filter(
        Usuario.id_usuario == id_usuario
    ).first()

    db.close()

    return usuario


def es_admin_general(usuario):

    return (
        usuario
        and usuario.rol == "Administrador"
        and usuario.id_sucursal is None
    )

def dashboard_por_rol(usuario):

    if not usuario:

        return "/"

    if usuario.rol == "Administrador":

        return "/admin-dashboard"

    if usuario.rol == "Recepcionista":

        return "/recepcion-dashboard"

    if usuario.rol == "Técnico":

        return "/tecnico-dashboard"

    return "/consulta"


def requiere_login(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:
        return None

    return usuario


@app.get("/", response_class=HTMLResponse)
def login_view(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={}
    )


@app.post("/login-web")
def login_web(
    request: Request,
    correo: str = Form(...),
    password: str = Form(...)
):

    db: Session = SessionLocal()

    usuario = db.query(Usuario).filter(
        Usuario.correo == correo
    ).first()

    db.close()

    if not usuario:

        return {
            "error": "Usuario no encontrado"
        }

    if usuario.contrasena_hash != password:

        return {
            "error": "Contraseña incorrecta"
        }

    request.session["id_usuario"] = usuario.id_usuario

    request.session["rol"] = usuario.rol

    request.session["id_sucursal"] = usuario.id_sucursal

    if usuario.rol == "Administrador":

        return RedirectResponse(
            url="/admin-dashboard",
            status_code=303
        )

    elif usuario.rol == "Recepcionista":

        return RedirectResponse(
            url="/recepcion-dashboard",
            status_code=303
        )

    elif usuario.rol == "Técnico":

        return RedirectResponse(
            url="/tecnico-dashboard",
            status_code=303
        )

    else:

        return RedirectResponse(
            url="/cliente-dashboard",
            status_code=303
        )

@app.get("/logout")
def logout(request: Request):

    request.session.clear()

    return RedirectResponse(
        url="/",
        status_code=303
    )


@app.get("/admin-dashboard", response_class=HTMLResponse)
def admin_dashboard(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    if not es_admin_general(usuario):

        sucursal = db.execute(text("""
            SELECT
                nombre_sucursal
            FROM Sucursales
            WHERE id_sucursal = :id_sucursal
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().first()

        db.close()

        return templates.TemplateResponse(
            request=request,
            name="admin_local_dashboard.html",
            context={
                "nombre_sucursal": sucursal.nombre_sucursal
            }
        )

    total_tickets = db.execute(text("""
        SELECT COUNT(*) AS total
        FROM Tickets_Reparacion
    """)).scalar()

    tickets_ingreso = db.execute(text("""
        SELECT COUNT(*) AS total
        FROM Tickets_Reparacion
        WHERE estado_proceso = 'Ingreso'
    """)).scalar()

    tickets_diagnostico = db.execute(text("""
        SELECT COUNT(*) AS total
        FROM Tickets_Reparacion
        WHERE estado_proceso = 'Diagnóstico'
    """)).scalar()

    tickets_reparacion = db.execute(text("""
        SELECT COUNT(*) AS total
        FROM Tickets_Reparacion
        WHERE estado_proceso = 'Reparación'
    """)).scalar()

    tickets_listos = db.execute(text("""
        SELECT COUNT(*) AS total
        FROM Tickets_Reparacion
        WHERE estado_proceso = 'Listo para Retiro'
    """)).scalar()

    total_clientes = db.execute(text("""
        SELECT COUNT(*) AS total
        FROM Usuarios
        WHERE rol = 'Cliente'
    """)).scalar()

    total_tecnicos = db.execute(text("""
        SELECT COUNT(*) AS total
        FROM Usuarios
        WHERE rol = 'Técnico'
    """)).scalar()

    total_ingresos = db.execute(text("""
    SELECT
        ISNULL(SUM(ISNULL(costo_estimado, 0)), 0) AS total
    FROM Tickets_Reparacion
""")).scalar()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={
            "total_tickets": total_tickets,
            "tickets_ingreso": tickets_ingreso,
            "tickets_diagnostico": tickets_diagnostico,
            "tickets_reparacion": tickets_reparacion,
            "tickets_listos": tickets_listos,
            "total_clientes": total_clientes,
            "total_tecnicos": total_tecnicos,
            "total_ingresos": total_ingresos
        }
    )


@app.get("/recepcion-dashboard", response_class=HTMLResponse)
def recepcion_dashboard(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:
        return RedirectResponse(url="/", status_code=303)

    if usuario.rol != "Recepcionista":

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    tickets = db.execute(text("""
        SELECT
            t.id_ticket,
            cliente.nombre AS cliente_nombre,
            tecnico.nombre AS tecnico_nombre,
            e.marca,
            e.modelo,
            t.estado_proceso,
            t.estado_presupuesto,
            t.prioridad,
            t.fecha_ingreso
        FROM Tickets_Reparacion t
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        LEFT JOIN Usuarios tecnico
            ON t.id_tecnico = tecnico.id_usuario
        INNER JOIN Equipos e
            ON t.id_equipo = e.id_equipo
        WHERE t.id_sucursal = :id_sucursal
ORDER BY
    CASE
        WHEN LTRIM(RTRIM(t.prioridad)) = 'Alta' THEN 1
        ELSE 2
    END,
    CAST(SUBSTRING(t.id_ticket, 3, LEN(t.id_ticket)) AS INT) DESC
    """), {
        "id_sucursal": usuario.id_sucursal
    }).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="recepcion_dashboard.html",
        context={
            "tickets": tickets
        }
    )


@app.get("/tecnico-dashboard", response_class=HTMLResponse)
def tecnico_dashboard(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:
        return RedirectResponse(url="/", status_code=303)

    if usuario.rol != "Técnico":

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    tickets = db.execute(text("""
        SELECT
            t.id_ticket,
            cliente.nombre AS cliente_nombre,
            tecnico.nombre AS tecnico_nombre,
            e.marca,
            e.modelo,
            t.estado_proceso,
            t.estado_presupuesto,
            t.prioridad,
            t.costo_estimado
        FROM Tickets_Reparacion t
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        INNER JOIN Usuarios tecnico
            ON t.id_tecnico = tecnico.id_usuario
        INNER JOIN Equipos e
            ON t.id_equipo = e.id_equipo
        WHERE t.id_tecnico = :id_tecnico
AND t.estado_proceso <> 'Listo para Retiro'
ORDER BY
    CASE
        WHEN LTRIM(RTRIM(t.prioridad)) = 'Alta' THEN 1
        ELSE 2
    END,
    CAST(SUBSTRING(t.id_ticket, 3, LEN(t.id_ticket)) AS INT) DESC
    """), {
        "id_tecnico": usuario.id_usuario
    }).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="tecnico_dashboard.html",
        context={
            "tickets": tickets
        }
    )


@app.get("/cliente-dashboard", response_class=HTMLResponse)
def cliente_dashboard(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="cliente_dashboard.html",
        context={}
    )


@app.get("/tickets", response_class=HTMLResponse)
def tickets_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    consulta = """
        SELECT
            t.id_ticket,
            cliente.nombre AS cliente_nombre,
            tecnico.nombre AS tecnico_nombre,
            e.marca,
            e.modelo,
            t.estado_proceso,
            t.prioridad,
            t.costo_estimado
        FROM Tickets_Reparacion t
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        LEFT JOIN Usuarios tecnico
            ON t.id_tecnico = tecnico.id_usuario
        INNER JOIN Equipos e
            ON t.id_equipo = e.id_equipo
    """

    parametros = {}

    orden = """
        ORDER BY
            CASE
                WHEN LTRIM(RTRIM(t.prioridad)) = 'Alta' THEN 1
                ELSE 2
            END,
            CAST(SUBSTRING(t.id_ticket, 3, LEN(t.id_ticket)) AS INT) DESC
    """

    if es_admin_general(usuario):

        consulta += orden

    elif usuario.rol == "Administrador":

        consulta += """
            WHERE t.id_sucursal = :id_sucursal
        """

        consulta += orden

        parametros["id_sucursal"] = usuario.id_sucursal

    elif usuario.rol == "Recepcionista":

        consulta += """
            WHERE t.id_sucursal = :id_sucursal
        """

        consulta += orden

        parametros["id_sucursal"] = usuario.id_sucursal

    elif usuario.rol == "Técnico":

        consulta += """
            WHERE t.id_tecnico = :id_usuario
        """

        consulta += orden

        parametros["id_usuario"] = usuario.id_usuario

    else:

        consulta += """
            WHERE t.id_cliente = :id_usuario
        """

        consulta += orden

        parametros["id_usuario"] = usuario.id_usuario

    tickets = db.execute(
        text(consulta),
        parametros
    ).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="tickets.html",
        context={
            "tickets": tickets
        }
    )


@app.get("/crear-ticket", response_class=HTMLResponse)
def crear_ticket_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/tickets",
            status_code=303
        )

    db = SessionLocal()

    ultimo_ticket = db.execute(text("""
        SELECT TOP 1 id_ticket
        FROM Tickets_Reparacion
        WHERE id_ticket LIKE 'TK%'
        ORDER BY CAST(SUBSTRING(id_ticket, 3, LEN(id_ticket)) AS INT) DESC
    """)).fetchone()

    if ultimo_ticket:

        numero = int(
            ultimo_ticket[0].replace("TK", "")
        ) + 1

    else:

        numero = 100

    nuevo_id = f"TK{numero}"

    if es_admin_general(usuario):

        clientes = db.execute(text("""
            SELECT id_usuario, nombre
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Cliente'
            ORDER BY nombre
        """)).mappings().all()

        recepcionistas = db.execute(text("""
            SELECT id_usuario, nombre
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Recepcionista'
            ORDER BY nombre
        """)).mappings().all()

        sucursales = db.execute(text("""
            SELECT id_sucursal, nombre_sucursal
            FROM Sucursales
            ORDER BY id_sucursal
        """)).mappings().all()

        equipos = db.execute(text("""
            SELECT
                e.id_equipo,
                e.id_cliente,
                cliente.nombre AS cliente_nombre,
                e.marca,
                e.modelo,
                e.imei_serie
            FROM Equipos e
            INNER JOIN Usuarios cliente
                ON e.id_cliente = cliente.id_usuario
            ORDER BY cliente.nombre, e.marca, e.modelo
        """)).mappings().all()

    else:

        clientes = db.execute(text("""
            SELECT id_usuario, nombre
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Cliente'
            AND id_sucursal = :id_sucursal
            ORDER BY nombre
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

        recepcionistas = db.execute(text("""
            SELECT id_usuario, nombre
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Recepcionista'
            AND id_sucursal = :id_sucursal
            ORDER BY nombre
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

        sucursales = db.execute(text("""
            SELECT id_sucursal, nombre_sucursal
            FROM Sucursales
            WHERE id_sucursal = :id_sucursal
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

        equipos = db.execute(text("""
            SELECT
                e.id_equipo,
                e.id_cliente,
                cliente.nombre AS cliente_nombre,
                e.marca,
                e.modelo,
                e.imei_serie
            FROM Equipos e
            INNER JOIN Usuarios cliente
                ON e.id_cliente = cliente.id_usuario
            WHERE e.id_sucursal = :id_sucursal
            ORDER BY cliente.nombre, e.marca, e.modelo
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="crear_ticket.html",
        context={
            "nuevo_id": nuevo_id,
            "clientes": clientes,
            "recepcionistas": recepcionistas,
            "sucursales": sucursales,
            "equipos": equipos,
            "url_volver": dashboard_por_rol(usuario)
        }
    )


@app.post("/guardar-ticket")
def guardar_ticket(

    request: Request,

    id_cliente: int = Form(...),

    id_equipo: int = Form(...),

    descripcion_falla: str = Form(...),

    prioridad: str = Form(...),

    id_recepcionista: int = Form(...),

    id_sucursal: int = Form(...)

):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/tickets",
            status_code=303
        )

    if not es_admin_general(usuario):

        id_sucursal = usuario.id_sucursal

    db: Session = SessionLocal()

    equipo = db.execute(text("""
        SELECT
            id_equipo,
            id_cliente,
            id_sucursal
        FROM Equipos
        WHERE id_equipo = :id_equipo
    """), {
        "id_equipo": id_equipo
    }).mappings().first()

    if not equipo:

        db.close()

        return {
            "error": "Equipo no encontrado"
        }

    if equipo.id_cliente != id_cliente:

        db.close()

        return {
            "error": "El equipo seleccionado no pertenece al cliente seleccionado"
        }

    if equipo.id_sucursal != id_sucursal:

        db.close()

        return {
            "error": "El equipo seleccionado no pertenece a la sucursal seleccionada"
        }

    ultimo_ticket = db.execute(text("""
        SELECT TOP 1 id_ticket
        FROM Tickets_Reparacion
        WHERE id_ticket LIKE 'TK%'
        ORDER BY CAST(SUBSTRING(id_ticket, 3, LEN(id_ticket)) AS INT) DESC
    """)).fetchone()

    if ultimo_ticket:

        ultimo_numero = int(
            ultimo_ticket[0].replace("TK", "")
        )

        nuevo_numero = ultimo_numero + 1

    else:

        nuevo_numero = 100

    nuevo_id = f"TK{nuevo_numero}"

    nuevo_ticket = Ticket(

        id_ticket=nuevo_id,

        id_equipo=id_equipo,

        id_cliente=id_cliente,

        id_tecnico=None,

        id_recepcionista=id_recepcionista,

        id_sucursal=id_sucursal,

        descripcion_falla=descripcion_falla,

        prioridad=prioridad,

        estado_proceso="Ingreso",

        estado_presupuesto="Pendiente",

        diagnostico_tecnico=None,

        costo_estimado=0,

        monto_repuestos_estimado=0,

        monto_mano_obra_estimado=0,

        informe_tecnico=None,

        sincronizado_cloud=True,

        tiempo_estimado_entrega=None
    )

    db.add(nuevo_ticket)

    db.commit()

    db.close()

    if usuario.rol == "Recepcionista":

        return RedirectResponse(
        url="/recepcion-dashboard",
        status_code=303
    )

    return RedirectResponse(
    url="/asignar-tecnicos",
    status_code=303
)

@app.get("/consulta", response_class=HTMLResponse)
def consulta_view(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="consulta.html",
        context={}
    )


@app.post("/consulta-ticket", response_class=HTMLResponse)
def consulta_ticket(
    request: Request,
    id_ticket: str = Form(...)
):

    db = SessionLocal()

    ticket = db.execute(text("""
        SELECT
            t.id_ticket,
            cliente.nombre AS cliente_nombre,
            e.marca,
            e.modelo,
            t.estado_proceso,
            t.estado_presupuesto,
            t.prioridad,
            t.costo_estimado,
            t.diagnostico_tecnico,
            t.descripcion_falla
        FROM Tickets_Reparacion t
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        INNER JOIN Equipos e
            ON t.id_equipo = e.id_equipo
        WHERE t.id_ticket = :id_ticket
    """), {
        "id_ticket": id_ticket
    }).mappings().first()

    resultado_busqueda = 1 if ticket else 0

    id_ticket_encontrado = ticket.id_ticket if ticket else None

    db.execute(text("""
        INSERT INTO Bitacora_Accesos_Clientes
        (
            identificador_ingresado,
            id_ticket_encontrado,
            resultado_busqueda
        )
        VALUES
        (
            :identificador_ingresado,
            :id_ticket_encontrado,
            :resultado_busqueda
        )
    """), {
        "identificador_ingresado": id_ticket,
        "id_ticket_encontrado": id_ticket_encontrado,
        "resultado_busqueda": resultado_busqueda
    })

    db.commit()

    progreso = 0
    etapa_actual = 0

    if ticket:

        estados = {
            "Ingreso": 15,
            "Diagnóstico": 30,
            "Espera de Partes": 45,
            "Reparación": 65,
            "Comprobación de equipo": 85,
            "Listo para Retiro": 100
        }

        etapas = {
            "Ingreso": 1,
            "Diagnóstico": 2,
            "Espera de Partes": 3,
            "Reparación": 4,
            "Comprobación de equipo": 5,
            "Listo para Retiro": 6
        }

        progreso = estados.get(ticket.estado_proceso, 0)

        etapa_actual = etapas.get(ticket.estado_proceso, 0)

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="resultado_consulta.html",
        context={
            "ticket": ticket,
            "progreso": progreso,
            "etapa_actual": etapa_actual
        }
    )


@app.get("/ticket/{id_ticket}", response_class=HTMLResponse)
def ver_ticket(
    request: Request,
    id_ticket: str
):

    db = SessionLocal()

    ticket = db.execute(text("""
        SELECT
            t.id_ticket,
            cliente.nombre AS cliente_nombre,
            tecnico.nombre AS tecnico_nombre,
            e.marca,
            e.modelo,
            f.id_factura,
            t.descripcion_falla,
            t.estado_proceso,
            t.estado_presupuesto,
            t.prioridad,
            t.diagnostico_tecnico,
            t.costo_estimado,
            t.monto_repuestos_estimado,
            t.monto_mano_obra_estimado,
            s.nombre_sucursal
        FROM Tickets_Reparacion t
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        INNER JOIN Usuarios tecnico
            ON t.id_tecnico = tecnico.id_usuario
        INNER JOIN Equipos e
            ON t.id_equipo = e.id_equipo
        INNER JOIN Sucursales s
            ON t.id_sucursal = s.id_sucursal
        LEFT JOIN Facturas f
            ON t.id_ticket = f.id_ticket    
        WHERE t.id_ticket = :id_ticket
    """), {
        "id_ticket": id_ticket
    }).mappings().first()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="detalle_ticket.html",
        context={
            "ticket": ticket
        }
    )


@app.post("/actualizar-ticket/{id_ticket}")
def actualizar_ticket(

    request: Request,

    id_ticket: str,

    estado_proceso: str = Form(...),

    estado_presupuesto: str = Form(...),

    diagnostico_tecnico: str = Form(...),

    monto_repuestos_estimado: float = Form(...),

    monto_mano_obra_estimado: float = Form(...)

):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    ticket = (
        db.query(Ticket)
        .filter(Ticket.id_ticket == id_ticket)
        .first()
    )

    if ticket:

        if usuario.rol == "Técnico" and ticket.id_tecnico != usuario.id_usuario:

            db.close()

            return RedirectResponse(
                url="/tecnico-dashboard",
                status_code=303
            )

        if usuario.rol == "Administrador":

            if not es_admin_general(usuario):

                if ticket.id_sucursal != usuario.id_sucursal:

                    db.close()

                    return RedirectResponse(
                        url="/tickets",
                        status_code=303
                    )

        total_estimado = monto_repuestos_estimado + monto_mano_obra_estimado

        ticket.estado_proceso = estado_proceso

        ticket.estado_presupuesto = estado_presupuesto

        ticket.diagnostico_tecnico = diagnostico_tecnico

        ticket.monto_repuestos_estimado = monto_repuestos_estimado

        ticket.monto_mano_obra_estimado = monto_mano_obra_estimado

        ticket.costo_estimado = total_estimado

        db.commit()

        if estado_proceso == "Listo para Retiro":

            factura_existente = db.execute(text("""
                SELECT id_factura
                FROM Facturas
                WHERE id_ticket = :id_ticket
            """), {
                "id_ticket": id_ticket
            }).fetchone()

            if not factura_existente:

                datos_factura = db.execute(text("""
                    SELECT
                        t.id_ticket,
                        t.costo_estimado,
                        t.monto_repuestos_estimado,
                        t.monto_mano_obra_estimado,
                        cliente.nombre AS cliente_nombre,
                        ISNULL(cliente.nit, 'CF') AS cliente_nit
                    FROM Tickets_Reparacion t
                    INNER JOIN Usuarios cliente
                        ON t.id_cliente = cliente.id_usuario
                    WHERE t.id_ticket = :id_ticket
                """), {
                    "id_ticket": id_ticket
                }).mappings().first()

                db.execute(text("""
                    INSERT INTO Facturas
                    (
                        id_ticket,
                        nit_cliente,
                        nombre_facturacion,
                        direccion_facturacion,
                        monto_repuestos,
                        monto_mano_obra,
                        monto_iva,
                        monto_total,
                        estado_emision,
                        fecha_emision
                    )
                    VALUES
                    (
                        :id_ticket,
                        :nit_cliente,
                        :nombre_facturacion,
                        :direccion_facturacion,
                        :monto_repuestos,
                        :monto_mano_obra,
                        0,
                        :monto_total,
                        'Emitida',
                        GETDATE()
                    )
                """), {
                    "id_ticket": datos_factura.id_ticket,
                    "nit_cliente": datos_factura.cliente_nit,
                    "nombre_facturacion": datos_factura.cliente_nombre,
                    "direccion_facturacion": "Ciudad",
                    "monto_repuestos": datos_factura.monto_repuestos_estimado or 0,
                    "monto_mano_obra": datos_factura.monto_mano_obra_estimado or 0,
                    "monto_total": datos_factura.costo_estimado or 0
                })

                db.commit()

    db.close()

    return RedirectResponse(
        url=f"/ticket/{id_ticket}",
        status_code=303
    )

@app.get("/inventario", response_class=HTMLResponse)
def inventario_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url=dashboard_por_rol(usuario),
            status_code=303
        )

    db = SessionLocal()

    consulta = """
        SELECT
            i.id_repuesto,
            i.id_sucursal,
            s.nombre_sucursal,
            i.nombre_repuesto,
            i.stock_actual,
            i.stock_minimo_critico,
            i.precio_costo,
            i.precio_venta
        FROM Inventario_Repuestos i
        INNER JOIN Sucursales s
            ON i.id_sucursal = s.id_sucursal
    """

    parametros = {}

    if not es_admin_general(usuario):

        consulta += """
            WHERE i.id_sucursal = :id_sucursal
        """

        parametros["id_sucursal"] = usuario.id_sucursal

    consulta += """
        ORDER BY
            s.nombre_sucursal,
            i.nombre_repuesto
    """

    repuestos = db.execute(
        text(consulta),
        parametros
    ).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="inventario.html",
        context={
            "repuestos": repuestos,
            "admin_general": es_admin_general(usuario)
        }
    )

@app.get("/inventario/nuevo", response_class=HTMLResponse)
def nuevo_repuesto_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        return RedirectResponse(
            url="/inventario",
            status_code=303
        )

    db = SessionLocal()

    sucursales = db.execute(text("""
        SELECT
            id_sucursal,
            nombre_sucursal
        FROM Sucursales
        ORDER BY id_sucursal
    """)).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="form_repuesto.html",
        context={
            "sucursales": sucursales,
            "repuesto": None,
            "accion": "/inventario/guardar"
        }
    )


@app.get("/facturas", response_class=HTMLResponse)
def facturas_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    consulta = """
        SELECT
            f.id_factura,
            f.id_ticket,
            f.nit_cliente,
            f.nombre_facturacion,
            f.direccion_facturacion,
            f.monto_repuestos,
            f.monto_mano_obra,
            f.monto_total,
            f.estado_emision,
            f.fecha_emision,
            cliente.nombre AS cliente_nombre,
            t.estado_proceso,
            s.nombre_sucursal
        FROM Facturas f
        INNER JOIN Tickets_Reparacion t
            ON f.id_ticket = t.id_ticket
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        INNER JOIN Sucursales s
            ON t.id_sucursal = s.id_sucursal
        WHERE t.estado_proceso = 'Listo para Retiro'
    """

    parametros = {}

    if not es_admin_general(usuario):

        consulta += """
            AND t.id_sucursal = :id_sucursal
        """

        parametros["id_sucursal"] = usuario.id_sucursal

    consulta += """
        ORDER BY f.fecha_emision DESC
    """

    facturas = db.execute(
        text(consulta),
        parametros
    ).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="facturas.html",
        context={
            "facturas": facturas
        }
    )

@app.get("/gastos", response_class=HTMLResponse)
def gastos_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        return RedirectResponse(
            url="/admin-dashboard",
            status_code=303
        )

    db = SessionLocal()

    resumen = db.execute(text("""
    SELECT
        (
            ISNULL(p.total_planilla, 0)
            + ISNULL(g.total_servicios, 0)
            + ISNULL(g.total_licencias, 0)
            + ISNULL(g.total_otros, 0)
        ) AS total_gastos,

        ISNULL(p.total_planilla, 0) AS total_planilla,

        ISNULL(g.total_servicios, 0) AS total_servicios,

        ISNULL(g.total_licencias, 0) AS total_licencias,

        ISNULL(g.total_otros, 0) AS total_otros

    FROM
    (
        SELECT
            ISNULL(SUM(
                CASE
                    WHEN tipo_gasto = 'Servicios_Publicos' THEN monto
                    ELSE 0
                END
            ), 0) AS total_servicios,

            ISNULL(SUM(
                CASE
                    WHEN tipo_gasto = 'Licencias_Software' THEN monto
                    ELSE 0
                END
            ), 0) AS total_licencias,

            ISNULL(SUM(
                CASE
                    WHEN tipo_gasto NOT IN (
                        'Planilla_Sueldos',
                        'Servicios_Publicos',
                        'Licencias_Software'
                    ) THEN monto
                    ELSE 0
                END
            ), 0) AS total_otros

        FROM Gastos_Planilla
    ) g

    CROSS JOIN
    (
        SELECT
            ISNULL(SUM(total_pagar), 0) AS total_planilla
        FROM Planilla_Empleados
    ) p
""")).mappings().first()

    gastos_sucursal = db.execute(text("""
        SELECT
            s.nombre_sucursal,

            ISNULL(g.total_sucursal, 0) + ISNULL(p.planilla, 0) AS total_sucursal,

            ISNULL(p.planilla, 0) AS planilla,

            ISNULL(g.servicios, 0) AS servicios,

            ISNULL(g.licencias, 0) AS licencias,

            ISNULL(g.otros, 0) AS otros

        FROM Sucursales s

        LEFT JOIN
        (
            SELECT
                id_sucursal,

                ISNULL(SUM(
                    CASE
                        WHEN tipo_gasto = 'Servicios_Publicos' THEN monto
                        ELSE 0
                    END
                ), 0) AS servicios,

                ISNULL(SUM(
                    CASE
                        WHEN tipo_gasto = 'Licencias_Software' THEN monto
                        ELSE 0
                    END
                ), 0) AS licencias,

                ISNULL(SUM(
                    CASE
                        WHEN tipo_gasto NOT IN (
                            'Planilla_Sueldos',
                            'Servicios_Publicos',
                            'Licencias_Software'
                        ) THEN monto
                        ELSE 0
                    END
                ), 0) AS otros,

                ISNULL(SUM(
                    CASE
                        WHEN tipo_gasto <> 'Planilla_Sueldos' THEN monto
                        ELSE 0
                    END
                ), 0) AS total_sucursal

            FROM Gastos_Planilla

            GROUP BY id_sucursal
        ) g
            ON s.id_sucursal = g.id_sucursal

        LEFT JOIN
        (
            SELECT
                id_sucursal,
                ISNULL(SUM(total_pagar), 0) AS planilla
            FROM Planilla_Empleados
            GROUP BY id_sucursal
        ) p
            ON s.id_sucursal = p.id_sucursal

        ORDER BY
            s.id_sucursal
    """)).mappings().all()

    planilla_empleados = db.execute(text("""
        SELECT
            p.id_planilla,
            u.nombre AS empleado,
            u.rol,
            s.nombre_sucursal,
            p.sueldo_base,
            p.bonificacion,
            p.descuentos,
            p.total_pagar,
            p.fecha_registro
        FROM Planilla_Empleados p

        INNER JOIN Usuarios u
            ON p.id_usuario = u.id_usuario

        INNER JOIN Sucursales s
            ON p.id_sucursal = s.id_sucursal

        ORDER BY
            s.nombre_sucursal,
            u.rol,
            u.nombre
    """)).mappings().all()

    gastos = db.execute(text("""
        SELECT
            g.id_gasto,
            s.nombre_sucursal,
            g.tipo_gasto,
            g.monto,
            g.fecha_registro AS fecha_gasto
        FROM Gastos_Planilla g

        INNER JOIN Sucursales s
            ON g.id_sucursal = s.id_sucursal

        ORDER BY
            g.fecha_registro DESC,
            g.id_gasto DESC
    """)).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="gastos.html",
        context={
            "resumen": resumen,
            "gastos_sucursal": gastos_sucursal,
            "gastos": gastos,
            "planilla_empleados": planilla_empleados
        }
    )

@app.get("/bitacoras", response_class=HTMLResponse)
def bitacoras_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    parametros = {}

    filtro_errores = ""
    filtro_accesos = ""

    if not es_admin_general(usuario):

        filtro_errores = """
            WHERE b.id_sucursal = :id_sucursal
        """

        filtro_accesos = """
            WHERE t.id_sucursal = :id_sucursal
        """

        parametros["id_sucursal"] = usuario.id_sucursal

    errores = db.execute(text(f"""
        SELECT
            b.id_log,
            b.tipo_error,
            s.nombre_sucursal,
            b.descripcion_error,
            b.fecha_hora
        FROM Bitacora_Errores b
        LEFT JOIN Sucursales s
            ON b.id_sucursal = s.id_sucursal
        {filtro_errores}
        ORDER BY b.fecha_hora DESC
    """), parametros).mappings().all()

    accesos = db.execute(text(f"""
        SELECT
            a.id_acceso,
            a.identificador_ingresado,
            a.id_ticket_encontrado,
            a.resultado_busqueda,
            a.fecha_hora_intento
        FROM Bitacora_Accesos_Clientes a
        LEFT JOIN Tickets_Reparacion t
            ON a.id_ticket_encontrado = t.id_ticket
        {filtro_accesos}
        ORDER BY a.fecha_hora_intento DESC
    """), parametros).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="bitacoras.html",
        context={
            "errores": errores,
            "accesos": accesos
        }
    )

@app.get("/usuarios-admin", response_class=HTMLResponse)
def usuarios_admin_view(request: Request):

    db = SessionLocal()

    usuarios = db.execute(text("""
        SELECT
            u.id_usuario,
            u.dpi,
            u.nombre,
            u.correo,
            u.telefono,
            u.rol,
            s.nombre_sucursal
        FROM Usuarios u
        LEFT JOIN Sucursales s
            ON u.id_sucursal = s.id_sucursal
        ORDER BY u.rol, u.nombre
    """)).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="usuarios_admin.html",
        context={
            "usuarios": usuarios
        }
    )

@app.get("/sucursales", response_class=HTMLResponse)
def sucursales_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        return RedirectResponse(
            url="/admin-dashboard",
            status_code=303
        )

    db = SessionLocal()

    sucursales = db.execute(text("""
        SELECT
            s.id_sucursal,
            s.nombre_sucursal,

            ISNULL(u.total_usuarios, 0) AS total_usuarios,
            ISNULL(u.total_tecnicos, 0) AS total_tecnicos,
            ISNULL(u.total_recepcionistas, 0) AS total_recepcionistas,

            ISNULL(t.total_tickets, 0) AS total_tickets,
            ISNULL(t.total_estimado, 0) AS total_estimado

        FROM Sucursales s

        LEFT JOIN
        (
            SELECT
                id_sucursal,
                COUNT(*) AS total_usuarios,
                SUM(CASE WHEN LTRIM(RTRIM(rol)) = 'Técnico' THEN 1 ELSE 0 END) AS total_tecnicos,
                SUM(CASE WHEN LTRIM(RTRIM(rol)) = 'Recepcionista' THEN 1 ELSE 0 END) AS total_recepcionistas
            FROM Usuarios
            GROUP BY id_sucursal
        ) u
            ON s.id_sucursal = u.id_sucursal

        LEFT JOIN
        (
            SELECT
                id_sucursal,
                COUNT(*) AS total_tickets,
                SUM(ISNULL(costo_estimado, 0)) AS total_estimado
            FROM Tickets_Reparacion
            GROUP BY id_sucursal
        ) t
            ON s.id_sucursal = t.id_sucursal

        ORDER BY s.id_sucursal
    """)).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="sucursales.html",
        context={
            "sucursales": sucursales
        }
    )

@app.get("/equipos", response_class=HTMLResponse)
def equipos_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    consulta = """
        SELECT
            e.id_equipo,
            e.id_cliente,
            e.id_sucursal,
            cliente.nombre AS cliente_nombre,
            s.nombre_sucursal,
            e.categoria,
            e.marca,
            e.modelo,
            e.imei_serie,
            e.estado_fisico_inicial
        FROM Equipos e
        LEFT JOIN Usuarios cliente
            ON e.id_cliente = cliente.id_usuario
        LEFT JOIN Sucursales s
            ON e.id_sucursal = s.id_sucursal
    """

    parametros = {}

    if not es_admin_general(usuario):

        consulta += """
            WHERE e.id_sucursal = :id_sucursal
        """

        parametros["id_sucursal"] = usuario.id_sucursal

    consulta += """
        ORDER BY e.id_equipo DESC
    """

    equipos = db.execute(
        text(consulta),
        parametros
    ).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="equipos.html",
        context={
            "equipos": equipos,
            "usuario": usuario,
            "admin_general": es_admin_general(usuario)
        }
    )

@app.get("/asignar-tecnicos", response_class=HTMLResponse)
def asignar_tecnicos_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:
        return RedirectResponse(url="/", status_code=303)

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    parametros = {}

    filtro_sucursal = ""

    if not es_admin_general(usuario):

        filtro_sucursal = "AND t.id_sucursal = :id_sucursal"

        parametros["id_sucursal"] = usuario.id_sucursal

    tickets = db.execute(text(f"""
        SELECT
            t.id_ticket,
            cliente.nombre AS cliente_nombre,
            e.marca,
            e.modelo,
            s.nombre_sucursal,
            t.estado_proceso,
            t.prioridad
        FROM Tickets_Reparacion t
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        INNER JOIN Equipos e
            ON t.id_equipo = e.id_equipo
        INNER JOIN Sucursales s
            ON t.id_sucursal = s.id_sucursal
        WHERE t.id_tecnico IS NULL
            {filtro_sucursal}
            ORDER BY
                CASE
        WHEN LTRIM(RTRIM(t.prioridad)) = 'Alta' THEN 1
        ELSE 2
    END,
    CAST(SUBSTRING(t.id_ticket, 3, LEN(t.id_ticket)) AS INT) DESC
    """), parametros).mappings().all()

    if es_admin_general(usuario):

        tecnicos = db.execute(text("""
            SELECT id_usuario, nombre, id_sucursal
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Técnico'
            ORDER BY nombre
        """)).mappings().all()

    else:

        tecnicos = db.execute(text("""
            SELECT id_usuario, nombre, id_sucursal
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Técnico'
            AND id_sucursal = :id_sucursal
            ORDER BY nombre
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="asignar_tecnicos.html",
        context={
            "tickets": tickets,
            "tecnicos": tecnicos
        }
    )

@app.post("/guardar-asignacion-tecnico")
def guardar_asignacion_tecnico(
    request: Request,
    id_ticket: str = Form(...),
    id_tecnico: int = Form(...)
):

    usuario = obtener_usuario_actual(request)

    if not usuario:
        return RedirectResponse(url="/", status_code=303)

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    ticket = (
        db.query(Ticket)
        .filter(Ticket.id_ticket == id_ticket)
        .first()
    )

    tecnico = db.query(Usuario).filter(
        Usuario.id_usuario == id_tecnico
    ).first()

    if ticket and tecnico:

        if es_admin_general(usuario):

            ticket.id_tecnico = id_tecnico

        else:

            if (
                ticket.id_sucursal == usuario.id_sucursal
                and tecnico.id_sucursal == usuario.id_sucursal
            ):

                ticket.id_tecnico = id_tecnico

        db.commit()

    db.close()

    return RedirectResponse(
        url="/asignar-tecnicos",
        status_code=303
    )

@app.get("/registrar-cliente", response_class=HTMLResponse)
def registrar_cliente_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:
        return RedirectResponse(url="/", status_code=303)

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    if es_admin_general(usuario):

        sucursales = db.execute(text("""
            SELECT
                id_sucursal,
                nombre_sucursal
            FROM Sucursales
            ORDER BY id_sucursal
        """)).mappings().all()

    else:

        sucursales = db.execute(text("""
            SELECT
                id_sucursal,
                nombre_sucursal
            FROM Sucursales
            WHERE id_sucursal = :id_sucursal
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="registrar_cliente.html",
        context={
            "sucursales": sucursales,
            "url_volver": "/crear-ticket"
        }
    )


@app.post("/guardar-cliente")
def guardar_cliente(

    request: Request,

    dpi: str = Form(...),

    nit: str = Form(...),

    nombre: str = Form(...),

    correo: str = Form(...),

    telefono: str = Form(...),

    id_sucursal: int = Form(...)

):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        id_sucursal = usuario.id_sucursal

    db = SessionLocal()

    cliente_existente = db.query(Usuario).filter(
        Usuario.correo == correo
    ).first()

    if cliente_existente:

        db.close()

        return {
            "error": "Ya existe un usuario con ese correo"
        }

    nuevo_cliente = Usuario(

        dpi=dpi,

        nit=nit,

        nombre=nombre,

        correo=correo,

        telefono=telefono,

        contrasena_hash="cliente123",

        rol="Cliente",

        id_sucursal=id_sucursal
    )

    db.add(nuevo_cliente)

    db.commit()

    db.close()

    return RedirectResponse(
        url="/crear-ticket",
        status_code=303
    )


@app.post("/inventario/guardar")
def guardar_repuesto(
    request: Request,
    id_sucursal: int = Form(...),
    nombre_repuesto: str = Form(...),
    stock_actual: int = Form(...),
    stock_minimo_critico: int = Form(...),
    precio_costo: float = Form(...),
    precio_venta: float = Form(...)
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        return RedirectResponse(
            url="/inventario",
            status_code=303
        )

    db = SessionLocal()

    db.execute(text("""
        INSERT INTO Inventario_Repuestos
        (
            id_sucursal,
            nombre_repuesto,
            stock_actual,
            stock_minimo_critico,
            precio_costo,
            precio_venta
        )
        VALUES
        (
            :id_sucursal,
            :nombre_repuesto,
            :stock_actual,
            :stock_minimo_critico,
            :precio_costo,
            :precio_venta
        )
    """), {
        "id_sucursal": id_sucursal,
        "nombre_repuesto": nombre_repuesto,
        "stock_actual": stock_actual,
        "stock_minimo_critico": stock_minimo_critico,
        "precio_costo": precio_costo,
        "precio_venta": precio_venta
    })

    db.commit()

    db.close()

    return RedirectResponse(
        url="/inventario",
        status_code=303
    )


@app.get("/inventario/editar/{id_repuesto}", response_class=HTMLResponse)
def editar_repuesto_view(
    request: Request,
    id_repuesto: int
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        return RedirectResponse(
            url="/inventario",
            status_code=303
        )

    db = SessionLocal()

    repuesto = db.execute(text("""
        SELECT
            id_repuesto,
            id_sucursal,
            nombre_repuesto,
            stock_actual,
            stock_minimo_critico,
            precio_costo,
            precio_venta
        FROM Inventario_Repuestos
        WHERE id_repuesto = :id_repuesto
    """), {
        "id_repuesto": id_repuesto
    }).mappings().first()

    sucursales = db.execute(text("""
        SELECT
            id_sucursal,
            nombre_sucursal
        FROM Sucursales
        ORDER BY id_sucursal
    """)).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="form_repuesto.html",
        context={
            "sucursales": sucursales,
            "repuesto": repuesto,
            "accion": f"/inventario/actualizar/{id_repuesto}"
        }
    )



@app.post("/inventario/actualizar/{id_repuesto}")
def actualizar_repuesto(
    request: Request,
    id_repuesto: int,
    id_sucursal: int = Form(...),
    nombre_repuesto: str = Form(...),
    stock_actual: int = Form(...),
    stock_minimo_critico: int = Form(...),
    precio_costo: float = Form(...),
    precio_venta: float = Form(...)
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        return RedirectResponse(
            url="/inventario",
            status_code=303
        )

    db = SessionLocal()

    db.execute(text("""
        UPDATE Inventario_Repuestos
        SET
            id_sucursal = :id_sucursal,
            nombre_repuesto = :nombre_repuesto,
            stock_actual = :stock_actual,
            stock_minimo_critico = :stock_minimo_critico,
            precio_costo = :precio_costo,
            precio_venta = :precio_venta
        WHERE id_repuesto = :id_repuesto
    """), {
        "id_repuesto": id_repuesto,
        "id_sucursal": id_sucursal,
        "nombre_repuesto": nombre_repuesto,
        "stock_actual": stock_actual,
        "stock_minimo_critico": stock_minimo_critico,
        "precio_costo": precio_costo,
        "precio_venta": precio_venta
    })

    db.commit()

    db.close()

    return RedirectResponse(
        url="/inventario",
        status_code=303
    )


@app.get("/inventario/eliminar/{id_repuesto}")
def eliminar_repuesto(
    request: Request,
    id_repuesto: int
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        return RedirectResponse(
            url="/inventario",
            status_code=303
        )

    db = SessionLocal()

    db.execute(text("""
        DELETE FROM Inventario_Repuestos
        WHERE id_repuesto = :id_repuesto
    """), {
        "id_repuesto": id_repuesto
    })

    db.commit()

    db.close()

    return RedirectResponse(
        url="/inventario",
        status_code=303
    )

@app.get("/equipos/nuevo", response_class=HTMLResponse)
def nuevo_equipo_view(request: Request):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    if es_admin_general(usuario):

        clientes = db.execute(text("""
            SELECT
                id_usuario,
                nombre,
                id_sucursal
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Cliente'
            ORDER BY nombre
        """)).mappings().all()

        sucursales = db.execute(text("""
            SELECT
                id_sucursal,
                nombre_sucursal
            FROM Sucursales
            ORDER BY id_sucursal
        """)).mappings().all()

    else:

        clientes = db.execute(text("""
            SELECT
                id_usuario,
                nombre,
                id_sucursal
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Cliente'
            AND id_sucursal = :id_sucursal
            ORDER BY nombre
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

        sucursales = db.execute(text("""
            SELECT
                id_sucursal,
                nombre_sucursal
            FROM Sucursales
            WHERE id_sucursal = :id_sucursal
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="form_equipo.html",
        context={
            "equipo": None,
            "clientes": clientes,
            "sucursales": sucursales,
            "accion": "/equipos/guardar"
        }
    )


@app.post("/equipos/guardar")
def guardar_equipo(
    request: Request,
    id_cliente: int = Form(...),
    id_sucursal: int = Form(...),
    categoria: str = Form(...),
    marca: str = Form(...),
    modelo: str = Form(...),
    imei_serie: str = Form(...),
    contrasena_desbloqueo: str = Form(...),
    estado_fisico_inicial: str = Form(...)
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        id_sucursal = usuario.id_sucursal

    db = SessionLocal()

    cliente = db.query(Usuario).filter(
        Usuario.id_usuario == id_cliente
    ).first()

    if not cliente:

        db.close()

        return {
            "error": "Cliente no encontrado"
        }

    if not es_admin_general(usuario):

        if cliente.id_sucursal != usuario.id_sucursal:

            db.close()

            return RedirectResponse(
                url="/equipos",
                status_code=303
            )

    db.execute(text("""
        INSERT INTO Equipos
        (
            id_cliente,
            id_sucursal,
            categoria,
            marca,
            modelo,
            imei_serie,
            contrasena_desbloqueo,
            estado_fisico_inicial
        )
        VALUES
        (
            :id_cliente,
            :id_sucursal,
            :categoria,
            :marca,
            :modelo,
            :imei_serie,
            :contrasena_desbloqueo,
            :estado_fisico_inicial
        )
    """), {
        "id_cliente": id_cliente,
        "id_sucursal": id_sucursal,
        "categoria": categoria,
        "marca": marca,
        "modelo": modelo,
        "imei_serie": imei_serie,
        "contrasena_desbloqueo": contrasena_desbloqueo,
        "estado_fisico_inicial": estado_fisico_inicial
    })

    db.commit()

    db.close()

    return RedirectResponse(
        url="/equipos",
        status_code=303
    )


@app.get("/equipos/editar/{id_equipo}", response_class=HTMLResponse)
def editar_equipo_view(
    request: Request,
    id_equipo: int
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    equipo = db.execute(text("""
        SELECT
            id_equipo,
            id_cliente,
            id_sucursal,
            categoria,
            marca,
            modelo,
            imei_serie,
            contrasena_desbloqueo,
            estado_fisico_inicial
        FROM Equipos
        WHERE id_equipo = :id_equipo
    """), {
        "id_equipo": id_equipo
    }).mappings().first()

    if not equipo:

        db.close()

        return RedirectResponse(
            url="/equipos",
            status_code=303
        )

    if not es_admin_general(usuario):

        if equipo.id_sucursal != usuario.id_sucursal:

            db.close()

            return RedirectResponse(
                url="/equipos",
                status_code=303
            )

    if es_admin_general(usuario):

        clientes = db.execute(text("""
            SELECT
                id_usuario,
                nombre,
                id_sucursal
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Cliente'
            ORDER BY nombre
        """)).mappings().all()

        sucursales = db.execute(text("""
            SELECT
                id_sucursal,
                nombre_sucursal
            FROM Sucursales
            ORDER BY id_sucursal
        """)).mappings().all()

    else:

        clientes = db.execute(text("""
            SELECT
                id_usuario,
                nombre,
                id_sucursal
            FROM Usuarios
            WHERE LTRIM(RTRIM(rol)) = 'Cliente'
            AND id_sucursal = :id_sucursal
            ORDER BY nombre
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

        sucursales = db.execute(text("""
            SELECT
                id_sucursal,
                nombre_sucursal
            FROM Sucursales
            WHERE id_sucursal = :id_sucursal
        """), {
            "id_sucursal": usuario.id_sucursal
        }).mappings().all()

    db.close()

    return templates.TemplateResponse(
        request=request,
        name="form_equipo.html",
        context={
            "equipo": equipo,
            "clientes": clientes,
            "sucursales": sucursales,
            "accion": f"/equipos/actualizar/{id_equipo}"
        }
    )


@app.post("/equipos/actualizar/{id_equipo}")
def actualizar_equipo(
    request: Request,
    id_equipo: int,
    id_cliente: int = Form(...),
    id_sucursal: int = Form(...),
    categoria: str = Form(...),
    marca: str = Form(...),
    modelo: str = Form(...),
    imei_serie: str = Form(...),
    contrasena_desbloqueo: str = Form(...),
    estado_fisico_inicial: str = Form(...)
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if not es_admin_general(usuario):

        id_sucursal = usuario.id_sucursal

    db = SessionLocal()

    equipo = db.execute(text("""
        SELECT
            id_equipo,
            id_sucursal
        FROM Equipos
        WHERE id_equipo = :id_equipo
    """), {
        "id_equipo": id_equipo
    }).mappings().first()

    if not equipo:

        db.close()

        return RedirectResponse(
            url="/equipos",
            status_code=303
        )

    if not es_admin_general(usuario):

        if equipo.id_sucursal != usuario.id_sucursal:

            db.close()

            return RedirectResponse(
                url="/equipos",
                status_code=303
            )

    cliente = db.query(Usuario).filter(
        Usuario.id_usuario == id_cliente
    ).first()

    if not cliente:

        db.close()

        return {
            "error": "Cliente no encontrado"
        }

    if not es_admin_general(usuario):

        if cliente.id_sucursal != usuario.id_sucursal:

            db.close()

            return RedirectResponse(
                url="/equipos",
                status_code=303
            )

    db.execute(text("""
        UPDATE Equipos
        SET
            id_cliente = :id_cliente,
            id_sucursal = :id_sucursal,
            categoria = :categoria,
            marca = :marca,
            modelo = :modelo,
            imei_serie = :imei_serie,
            contrasena_desbloqueo = :contrasena_desbloqueo,
            estado_fisico_inicial = :estado_fisico_inicial
        WHERE id_equipo = :id_equipo
    """), {
        "id_equipo": id_equipo,
        "id_cliente": id_cliente,
        "id_sucursal": id_sucursal,
        "categoria": categoria,
        "marca": marca,
        "modelo": modelo,
        "imei_serie": imei_serie,
        "contrasena_desbloqueo": contrasena_desbloqueo,
        "estado_fisico_inicial": estado_fisico_inicial
    })

    db.commit()

    db.close()

    return RedirectResponse(
        url="/equipos",
        status_code=303
    )


@app.get("/equipos/eliminar/{id_equipo}")
def eliminar_equipo(
    request: Request,
    id_equipo: int
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol not in ["Administrador", "Recepcionista"]:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    db = SessionLocal()

    equipo = db.execute(text("""
        SELECT
            id_equipo,
            id_sucursal
        FROM Equipos
        WHERE id_equipo = :id_equipo
    """), {
        "id_equipo": id_equipo
    }).mappings().first()

    if not equipo:

        db.close()

        return RedirectResponse(
            url="/equipos",
            status_code=303
        )

    if not es_admin_general(usuario):

        if equipo.id_sucursal != usuario.id_sucursal:

            db.close()

            return RedirectResponse(
                url="/equipos",
                status_code=303
            )

    usado = db.execute(text("""
        SELECT COUNT(*)
        FROM Tickets_Reparacion
        WHERE id_equipo = :id_equipo
    """), {
        "id_equipo": id_equipo
    }).scalar()

    if usado > 0:

        db.close()

        return {
            "error": "No se puede eliminar este equipo porque ya tiene tickets asociados"
        }

    db.execute(text("""
        DELETE FROM Equipos
        WHERE id_equipo = :id_equipo
    """), {
        "id_equipo": id_equipo
    })

    db.commit()

    db.close()

    return RedirectResponse(
        url="/equipos",
        status_code=303
    )

@app.get("/generar-factura/{id_ticket}")
def generar_factura(
    request: Request,
    id_ticket: str
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url="/tickets",
            status_code=303
        )

    db = SessionLocal()

    ticket = db.execute(text("""
        SELECT
            t.id_ticket,
            t.estado_proceso,
            t.id_sucursal,
            t.costo_estimado,
            t.monto_repuestos_estimado,
            t.monto_mano_obra_estimado,
            cliente.nombre AS cliente_nombre,
            ISNULL(cliente.nit, 'CF') AS cliente_nit
        FROM Tickets_Reparacion t
        INNER JOIN Usuarios cliente
            ON t.id_cliente = cliente.id_usuario
        WHERE t.id_ticket = :id_ticket
    """), {
        "id_ticket": id_ticket
    }).mappings().first()

    if not ticket:

        db.close()

        return {
            "error": "Ticket no encontrado"
        }

    if not es_admin_general(usuario):

        if ticket.id_sucursal != usuario.id_sucursal:

            db.close()

            return RedirectResponse(
                url="/tickets",
                status_code=303
            )

    if ticket.estado_proceso != "Listo para Retiro":

        db.close()

        return {
            "error": "Solo se puede generar factura cuando el ticket está en Listo para Retiro"
        }

    factura_existente = db.execute(text("""
        SELECT id_factura
        FROM Facturas
        WHERE id_ticket = :id_ticket
    """), {
        "id_ticket": id_ticket
    }).fetchone()

    if factura_existente:

        id_factura = factura_existente[0]

        db.close()

        return RedirectResponse(
            url=f"/factura-pdf/{id_factura}",
            status_code=303
        )

    total_factura = (
        float(ticket.monto_repuestos_estimado or 0)
        + float(ticket.monto_mano_obra_estimado or 0)
    )

    resultado = db.execute(text("""
        INSERT INTO Facturas
        (
            id_ticket,
            nit_cliente,
            nombre_facturacion,
            direccion_facturacion,
            monto_repuestos,
            monto_mano_obra,
            monto_iva,
            monto_total,
            estado_emision,
            fecha_emision
        )
        OUTPUT INSERTED.id_factura
        VALUES
        (
            :id_ticket,
            :nit_cliente,
            :nombre_facturacion,
            :direccion_facturacion,
            :monto_repuestos,
            :monto_mano_obra,
            0,
            :monto_total,
            'Emitida',
            GETDATE()
        )
    """), {
        "id_ticket": ticket.id_ticket,
        "nit_cliente": ticket.cliente_nit,
        "nombre_facturacion": ticket.cliente_nombre,
        "direccion_facturacion": "Ciudad",
        "monto_repuestos": ticket.monto_repuestos_estimado or 0,
        "monto_mano_obra": ticket.monto_mano_obra_estimado or 0,
        "monto_total": total_factura
    })

    id_factura = resultado.fetchone()[0]

    db.commit()

    db.close()

    return RedirectResponse(
        url=f"/factura-pdf/{id_factura}",
        status_code=303
    )

@app.get("/factura-pdf/{id_factura}")
def factura_pdf(
    request: Request,
    id_factura: int
):

    usuario = obtener_usuario_actual(request)

    if not usuario:

        return RedirectResponse(
            url="/",
            status_code=303
        )

    if usuario.rol != "Administrador":

        return RedirectResponse(
            url="/tickets",
            status_code=303
        )

    db = SessionLocal()

    factura = db.execute(text("""
        SELECT
            f.id_factura,
            f.id_ticket,
            f.nit_cliente,
            f.nombre_facturacion,
            f.direccion_facturacion,
            f.monto_repuestos,
            f.monto_mano_obra,
            f.monto_total,
            f.estado_emision,
            f.fecha_emision,

            t.id_sucursal,
            t.descripcion_falla,
            t.diagnostico_tecnico,

            e.categoria,
            e.marca,
            e.modelo,
            e.imei_serie,

            tecnico.nombre AS tecnico_nombre,

            s.nombre_sucursal

        FROM Facturas f

        INNER JOIN Tickets_Reparacion t
            ON f.id_ticket = t.id_ticket

        INNER JOIN Equipos e
            ON t.id_equipo = e.id_equipo

        LEFT JOIN Usuarios tecnico
            ON t.id_tecnico = tecnico.id_usuario

        INNER JOIN Sucursales s
            ON t.id_sucursal = s.id_sucursal

        WHERE f.id_factura = :id_factura
    """), {
        "id_factura": id_factura
    }).mappings().first()

    if not factura:

        db.close()

        return {
            "error": "Factura no encontrada"
        }

    if not es_admin_general(usuario):

        if factura.id_sucursal != usuario.id_sucursal:

            db.close()

            return RedirectResponse(
                url="/facturas",
                status_code=303
            )

    db.close()

    carpeta_pdf = "facturas_pdf"

    os.makedirs(carpeta_pdf, exist_ok=True)

    ruta_pdf = os.path.join(
        carpeta_pdf,
        f"factura_{factura.id_factura}.pdf"
    )

    c = canvas.Canvas(ruta_pdf, pagesize=letter)

    ancho, alto = letter

    # Encabezado
    c.setFillColorRGB(0.06, 0.13, 0.28)
    c.rect(0, alto - 3.2 * cm, ancho, 3.2 * cm, fill=True, stroke=False)

    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(2 * cm, alto - 1.3 * cm, "COMPUTRONIX")

    c.setFont("Helvetica", 10)
    c.drawString(2 * cm, alto - 1.85 * cm, "Servicio técnico y reparación de equipos")
    c.drawString(2 * cm, alto - 2.35 * cm, "Documento Tributario Electrónico - FEL")

    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(
        ancho - 2 * cm,
        alto - 1.3 * cm,
        f"Factura No. {factura.id_factura}"
    )

    c.setFont("Helvetica", 9)
    c.drawRightString(
        ancho - 2 * cm,
        alto - 1.85 * cm,
        f"Ticket: {factura.id_ticket}"
    )
    c.drawRightString(
        ancho - 2 * cm,
        alto - 2.35 * cm,
        f"Estado: {factura.estado_emision}"
    )

    # Datos FEL simulados
    y = alto - 4.2 * cm

    c.setFillColorRGB(0.06, 0.13, 0.28)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(2 * cm, y, "Datos FEL")

    y -= 0.6 * cm

    c.setFont("Helvetica", 10)
    c.setFillColorRGB(0, 0, 0)
    c.drawString(2 * cm, y, "Tipo DTE: FACT")
    c.drawString(8 * cm, y, "Serie: FEL-COMP")
    c.drawString(13 * cm, y, f"Número interno: {factura.id_factura}")

    y -= 0.5 * cm

    c.drawString(2 * cm, y, "Autorización SAT: DEMO-PROYECTO-ACADEMICO")
    c.drawString(10.5 * cm, y, f"Fecha emisión: {factura.fecha_emision}")

    y -= 0.9 * cm

    # Cliente
    c.setFillColorRGB(0.06, 0.13, 0.28)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(2 * cm, y, "Datos del Cliente")

    y -= 0.6 * cm

    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 10)
    c.drawString(2 * cm, y, f"Nombre: {factura.nombre_facturacion}")

    y -= 0.5 * cm

    c.drawString(2 * cm, y, f"NIT: {factura.nit_cliente}")

    y -= 0.5 * cm

    c.drawString(2 * cm, y, f"Dirección: {factura.direccion_facturacion}")

    y -= 0.5 * cm

    c.drawString(2 * cm, y, f"Sucursal: {factura.nombre_sucursal}")

    y -= 1.0 * cm

    # Equipo trabajado
    c.setFillColorRGB(0.06, 0.13, 0.28)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(2 * cm, y, "Equipo Trabajado")

    y -= 0.6 * cm

    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 10)

    equipo_texto = (
        f"{factura.categoria or ''} "
        f"{factura.marca or ''} "
        f"{factura.modelo or ''}"
    )

    c.drawString(
        2 * cm,
        y,
        f"Equipo: {equipo_texto}"
    )

    y -= 0.5 * cm

    c.drawString(
        2 * cm,
        y,
        f"IMEI / Serie: {factura.imei_serie or 'N/A'}"
    )

    y -= 0.9 * cm

    # Trabajo realizado
    c.setFillColorRGB(0.06, 0.13, 0.28)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(2 * cm, y, "Factura Realizada Por")

    y -= 0.6 * cm

    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 10)

    tecnico = factura.tecnico_nombre or "Técnico no asignado"

    c.drawString(
        2 * cm,
        y,
        f"Técnico responsable: {tecnico}"
    )

    y -= 0.5 * cm

    c.drawString(2 * cm, y, "Descripción del servicio:")

    y -= 0.5 * cm

    diagnostico = (
        factura.diagnostico_tecnico
        or "Servicio técnico realizado según diagnóstico del ticket."
    )

    diagnostico = diagnostico.replace("\n", " ")

    if len(diagnostico) > 115:

        diagnostico_linea_1 = diagnostico[:115]
        diagnostico_linea_2 = diagnostico[115:230]

    else:

        diagnostico_linea_1 = diagnostico
        diagnostico_linea_2 = ""

    c.drawString(
        2.3 * cm,
        y,
        diagnostico_linea_1
    )

    if diagnostico_linea_2:

        y -= 0.5 * cm

        c.drawString(
            2.3 * cm,
            y,
            diagnostico_linea_2
        )

    y -= 0.9 * cm

    # Tabla de montos
    c.setFillColorRGB(0.06, 0.13, 0.28)
    c.rect(
        2 * cm,
        y,
        ancho - 4 * cm,
        0.7 * cm,
        fill=True,
        stroke=False
    )

    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(2.3 * cm, y + 0.23 * cm, "Detalle")
    c.drawRightString(17.5 * cm, y + 0.23 * cm, "Monto")

    y -= 0.7 * cm

    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 10)

    c.rect(
        2 * cm,
        y,
        ancho - 4 * cm,
        0.7 * cm,
        fill=False,
        stroke=True
    )
    c.drawString(
        2.3 * cm,
        y + 0.23 * cm,
        "Repuestos utilizados en reparación"
    )
    c.drawRightString(
        17.5 * cm,
        y + 0.23 * cm,
        f"Q{factura.monto_repuestos}"
    )

    y -= 0.7 * cm

    c.rect(
        2 * cm,
        y,
        ancho - 4 * cm,
        0.7 * cm,
        fill=False,
        stroke=True
    )
    c.drawString(
        2.3 * cm,
        y + 0.23 * cm,
        "Mano de obra por servicio técnico"
    )
    c.drawRightString(
        17.5 * cm,
        y + 0.23 * cm,
        f"Q{factura.monto_mano_obra}"
    )

    y -= 1.0 * cm

    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(
        17.5 * cm,
        y,
        f"TOTAL: Q{factura.monto_total}"
    )

    y -= 1.0 * cm

    # Observaciones
    c.setFont("Helvetica-Bold", 11)
    c.drawString(2 * cm, y, "Falla reportada por el cliente:")

    y -= 0.5 * cm

    c.setFont("Helvetica", 9)

    descripcion = (
        factura.descripcion_falla
        or "No se registró descripción de falla."
    )

    descripcion = descripcion.replace("\n", " ")

    if len(descripcion) > 120:

        descripcion = descripcion[:120] + "..."

    c.drawString(
        2 * cm,
        y,
        descripcion
    )

    # Pie
    c.setFillColorRGB(0.25, 0.25, 0.25)
    c.setFont("Helvetica", 8)
    c.drawString(
        2 * cm,
        2 * cm,
        "Representación gráfica de documento FEL para fines académicos."
    )
    c.drawString(
        2 * cm,
        1.6 * cm,
        "Este documento no sustituye una certificación real SAT sin integración con certificador autorizado."
    )

    # QR simulado
    c.setFillColorRGB(0.06, 0.13, 0.28)
    c.rect(
        ancho - 4 * cm,
        1.5 * cm,
        2 * cm,
        2 * cm,
        fill=False,
        stroke=True
    )

    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(
        ancho - 3 * cm,
        2.4 * cm,
        "QR"
    )

    c.setFont("Helvetica", 6)
    c.drawCentredString(
        ancho - 3 * cm,
        2.1 * cm,
        "FEL DEMO"
    )

    c.save()

    return FileResponse(
        ruta_pdf,
        media_type="application/pdf",
        filename=f"factura_{factura.id_factura}.pdf"
    )