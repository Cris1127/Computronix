from sqlalchemy import Column
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import ForeignKey
from sqlalchemy import DateTime
from sqlalchemy import DECIMAL
from sqlalchemy import Text
from sqlalchemy import Boolean

from database import Base


class Sucursal(Base):

    __tablename__ = "Sucursales"

    id_sucursal = Column(Integer, primary_key=True)

    nombre_sucursal = Column(String(50))


class Usuario(Base):

    __tablename__ = "Usuarios"

    id_usuario = Column(Integer, primary_key=True)

    dpi = Column(String(13))

    nit = Column(String(20))

    nombre = Column(String(100))

    correo = Column(String(100))

    telefono = Column(String(20))

    contrasena_hash = Column(String(255))

    rol = Column(String(20))

    id_sucursal = Column(
        Integer,
        ForeignKey("Sucursales.id_sucursal")
    )


class Equipo(Base):

    __tablename__ = "Equipos"

    id_equipo = Column(Integer, primary_key=True)

    id_cliente = Column(
        Integer,
        ForeignKey("Usuarios.id_usuario")
    )

    id_sucursal = Column(
        Integer,
        ForeignKey("Sucursales.id_sucursal")
    )

    categoria = Column(String(30))

    marca = Column(String(50))

    modelo = Column(String(50))

    imei_serie = Column(String(100))

    contrasena_desbloqueo = Column(String(100))

    estado_fisico_inicial = Column(Text)


class Ticket(Base):

    __tablename__ = "Tickets_Reparacion"

    id_ticket = Column(String(20), primary_key=True)

    id_equipo = Column(
        Integer,
        ForeignKey("Equipos.id_equipo")
    )

    id_cliente = Column(
        Integer,
        ForeignKey("Usuarios.id_usuario")
    )

    id_tecnico = Column(
        Integer,
        ForeignKey("Usuarios.id_usuario")
    )

    id_recepcionista = Column(
        Integer,
        ForeignKey("Usuarios.id_usuario")
    )

    id_sucursal = Column(
        Integer,
        ForeignKey("Sucursales.id_sucursal")
    )

    descripcion_falla = Column(Text)

    prioridad = Column(String(10))

    estado_proceso = Column(String(30))

    estado_presupuesto = Column(String(20))

    diagnostico_tecnico = Column(Text)

    costo_estimado = Column(DECIMAL(10, 2))
    
    monto_repuestos_estimado = Column(DECIMAL(10,2))

    monto_mano_obra_estimado = Column(DECIMAL(10, 2))

    informe_tecnico = Column(Text)

    sincronizado_cloud = Column(Boolean)

    tiempo_estimado_entrega = Column(DateTime)


class InventarioRepuesto(Base):

    __tablename__ = "Inventario_Repuestos"

    id_repuesto = Column(Integer, primary_key=True)

    id_sucursal = Column(
        Integer,
        ForeignKey("Sucursales.id_sucursal")
    )

    nombre_repuesto = Column(String(100))

    stock_actual = Column(Integer)

    stock_minimo_critico = Column(Integer)

    precio_costo = Column(DECIMAL(10, 2))

    precio_venta = Column(DECIMAL(10, 2))


class Factura(Base):

    __tablename__ = "Facturas"

    id_factura = Column(Integer, primary_key=True)

    id_ticket = Column(
        String(20),
        ForeignKey("Tickets_Reparacion.id_ticket")
    )

    nit_cliente = Column(String(15))

    nombre_facturacion = Column(String(100))

    direccion_facturacion = Column(String(150))

    monto_repuestos = Column(DECIMAL(10, 2))

    monto_mano_obra = Column(DECIMAL(10, 2))

    monto_iva = Column(DECIMAL(10, 2))

    monto_total = Column(DECIMAL(10, 2))

    estado_emision = Column(String(20))

    fecha_emision = Column(DateTime)


class GastoPlanilla(Base):

    __tablename__ = "Gastos_Planilla"

    id_gasto = Column(Integer, primary_key=True)

    id_sucursal = Column(
        Integer,
        ForeignKey("Sucursales.id_sucursal")
    )

    tipo_gasto = Column(String(50))

    monto = Column(DECIMAL(10, 2))

    fecha_registro = Column(DateTime)


class BitacoraError(Base):

    __tablename__ = "Bitacora_Errores"

    id_log = Column(Integer, primary_key=True)

    tipo_error = Column(String(50))

    id_sucursal = Column(
        Integer,
        ForeignKey("Sucursales.id_sucursal")
    )

    descripcion_error = Column(Text)

    fecha_hora = Column(DateTime)


class BitacoraAccesoCliente(Base):

    __tablename__ = "Bitacora_Accesos_Clientes"

    id_acceso = Column(Integer, primary_key=True)

    identificador_ingresado = Column(String(100))

    id_ticket_encontrado = Column(
        String(20),
        ForeignKey("Tickets_Reparacion.id_ticket")
    )

    resultado_busqueda = Column(Boolean)

    fecha_hora_intento = Column(DateTime)