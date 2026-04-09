from . import caja
from flask import render_template, flash, redirect, url_for, request
from flask_login import login_required, current_user
from utils.security import role_required
from models import db, Caja as CajaModel, MovimientoCaja, Venta
from datetime import datetime


@caja.route('/', methods=['GET'])
@login_required
@role_required(1, 3)
def index():
    """Panel principal de caja"""
    # Obtener caja activa del usuario actual
    caja_activa = CajaModel.query.filter_by(
        id_usuario=current_user.id_usuario,
        estado='Abierta'
    ).first()
    
    # Obtener fecha actual
    hoy = datetime.now().date()
    
    # Ventas del día de hoy (solo del usuario actual si es cajero, o todas si es admin)
    if current_user.id_rol == 1:  # Administrador ve todas
        ventas_hoy = Venta.query.filter(db.func.date(Venta.fecha) == hoy).order_by(Venta.fecha.desc()).all()
    else:  # Cajero solo ve sus ventas
        ventas_hoy = Venta.query.filter(
            db.func.date(Venta.fecha) == hoy,
            Venta.id_usuario == current_user.id_usuario
        ).order_by(Venta.fecha.desc()).all()
    
    # Calcular totales
    total_ventas = sum(v.total for v in ventas_hoy)
    total_efectivo = sum(v.total for v in ventas_hoy if v.metodo_pago == 'Efectivo')
    total_tarjeta = sum(v.total for v in ventas_hoy if v.metodo_pago == 'Tarjeta')
    
    # Calcular porcentajes
    porcentaje_efectivo = (total_efectivo / total_ventas * 100) if total_ventas > 0 else 0
    porcentaje_tarjeta = (total_tarjeta / total_ventas * 100) if total_ventas > 0 else 0
    
    # Diferencia (si hay caja abierta)
    diferencia = 0
    if caja_activa:
        efectivo_sistema = caja_activa.monto_final or caja_activa.monto_inicial
        # Aquí se puede calcular diferencia con efectivo contado (se hace al cerrar)
    
    return render_template('caja/caja.html',
        caja_activa=caja_activa,
        ventas=ventas_hoy,
        total_ventas=total_ventas,
        total_efectivo=total_efectivo,
        total_tarjeta=total_tarjeta,
        porcentaje_efectivo=porcentaje_efectivo,
        porcentaje_tarjeta=porcentaje_tarjeta,
        hoy=hoy
    )

@caja.route('/abrir', methods=['GET', 'POST'])
@login_required
@role_required(1, 3)
def abrir():
    """Abrir caja con monto inicial"""
    # Verificar si ya hay una caja abierta para este usuario
    caja_existente = CajaModel.query.filter_by(
        id_usuario=current_user.id_usuario,
        estado='Abierta'
    ).first()
    
    if caja_existente:
        flash('Ya tienes una caja abierta. Debes cerrarla antes de abrir una nueva.', 'warning')
        return redirect(url_for('caja.index'))
    
    if request.method == 'POST':
        try:
            monto_inicial = float(request.form.get('monto_inicial', 0))
            
            if monto_inicial < 0:
                flash('El monto inicial no puede ser negativo', 'error')
                return redirect(url_for('caja.abrir'))
            
            nueva_caja = CajaModel(
                fecha=datetime.now(),
                monto_inicial=monto_inicial,
                monto_final=monto_inicial,
                estado='Abierta',
                id_usuario=current_user.id_usuario
            )
            db.session.add(nueva_caja)
            db.session.commit()
            
            flash(f'Caja abierta exitosamente con ${monto_inicial:.2f}', 'success')
            return redirect(url_for('caja.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al abrir caja: {str(e)}', 'error')
            return redirect(url_for('caja.abrir'))
    
    return render_template('caja/abrir_caja.html')


@caja.route('/cierre', methods=['GET', 'POST'])
@login_required
@role_required(1, 3)
def cierre():
    """Cerrar caja con arqueo"""
    caja_abierta = CajaModel.query.filter_by(
        id_usuario=current_user.id_usuario,
        estado='Abierta'
    ).order_by(CajaModel.fecha.desc()).first()
    
    if not caja_abierta:
        flash('No hay una caja abierta para cerrar', 'error')
        return redirect(url_for('caja.index'))
    
    # Obtener ventas del día
    hoy = datetime.now().date()
    ventas_hoy = Venta.query.filter(
        db.func.date(Venta.fecha) == hoy,
        Venta.id_usuario == current_user.id_usuario
    ).all()
    
    total_ventas = sum(v.total for v in ventas_hoy)
    total_efectivo = sum(v.total for v in ventas_hoy if v.metodo_pago == 'Efectivo')
    total_tarjeta = sum(v.total for v in ventas_hoy if v.metodo_pago == 'Tarjeta')
    
    if request.method == 'POST':
        try:
            efectivo_contado = float(request.form.get('efectivo_contado', 0))
            observaciones = request.form.get('observaciones', '')
            
            # Calcular diferencia
            efectivo_sistema = caja_abierta.monto_final or caja_abierta.monto_inicial
            diferencia = efectivo_contado - efectivo_sistema
            
            # Cerrar caja
            caja_abierta.estado = 'Cerrada'
            caja_abierta.monto_final = efectivo_contado
            
            db.session.commit()
            
            flash(f'Caja cerrada exitosamente. Diferencia: ${diferencia:.2f}', 'success')
            return redirect(url_for('caja.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al cerrar caja: {str(e)}', 'error')
            return redirect(url_for('caja.cierre'))
    
    return render_template('caja/cierre_caja.html',
        caja=caja_abierta,
        total_ventas=total_ventas,
        total_efectivo=total_efectivo,
        total_tarjeta=total_tarjeta,
        ventas=ventas_hoy)


@caja.route('/historial', methods=['GET'])
@login_required
@role_required(1, 3)
def historial():
    cierres = CajaModel.query.filter_by(estado='Cerrada').order_by(CajaModel.fecha.desc()).all()
    return render_template('caja/historial_cierre.html', cierres=cierres)


@caja.route('/ver-cierre/<int:id_caja>', methods=['GET'])
@login_required
@role_required(1, 3)
def ver_cierre(id_caja):
    caja_registro = CajaModel.query.get_or_404(id_caja)
    return render_template('caja/ver_cierre.html', caja=caja_registro, id=id_caja)


@caja.route('/anular/<int:id_venta>', methods=['GET', 'POST'])
@login_required
@role_required(1, 3)
def anular_venta(id_venta):
    """Anular una venta"""
    venta = Venta.query.get_or_404(id_venta)
    
    if request.method == 'POST':
        try:
            motivo = request.form.get('motivo', '')
            
            if not motivo:
                flash('Debe especificar un motivo de anulación', 'error')
                return redirect(url_for('caja.anular_venta', id_venta=id_venta))
            
            # Devolver stock a productos
            for detalle in venta.detalles:
                producto = detalle.producto
                producto.stock_actual += detalle.cantidad
            
            # Registrar egreso en caja si está abierta
            caja_activa = CajaModel.query.filter_by(
                id_usuario=current_user.id_usuario,
                estado='Abierta'
            ).first()
            
            if caja_activa:
                caja_activa.monto_final -= venta.total
            
            # Eliminar la venta
            db.session.delete(venta)
            db.session.commit()
            
            flash(f'Venta #{id_venta} anulada correctamente. Motivo: {motivo}', 'success')
            return redirect(url_for('caja.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al anular venta: {str(e)}', 'error')
            return redirect(url_for('caja.anular_venta', id_venta=id_venta))
    
    return render_template('caja/anular_venta.html', venta=venta, id=id_venta)