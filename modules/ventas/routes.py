from . import ventas
from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import db, Producto, Venta, DetalleVenta, Caja as CajaModel
from datetime import datetime, timedelta

@ventas.route('/')
@login_required
def index():
    """Dashboard de ventas"""
    hoy = datetime.now().date()
    
    # Ventas del día
    ventas_hoy = Venta.query.filter(db.func.date(Venta.fecha) == hoy).order_by(Venta.fecha.desc()).all()
    total_ventas_hoy = sum(v.total for v in ventas_hoy)
    
    # Productos más vendidos (últimos 30 días)
    from sqlalchemy import func
    productos_vendidos = db.session.query(
        Producto.nombre,
        func.sum(DetalleVenta.cantidad).label('total_vendido')
    ).join(DetalleVenta, DetalleVenta.id_producto == Producto.id_producto)\
     .join(Venta, Venta.id_venta == DetalleVenta.id_venta)\
     .filter(Venta.fecha >= datetime.now() - timedelta(days=30))\
     .group_by(Producto.id_producto)\
     .order_by(func.sum(DetalleVenta.cantidad).desc())\
     .limit(5).all()
    
    # Producción pendiente (ajusta según tu lógica)
    produccion_pendiente = 0
    
    return render_template('ventas/index.html',
        ventas_hoy=ventas_hoy,
        total_ventas_hoy=total_ventas_hoy,
        productos_vendidos=productos_vendidos,
        produccion_pendiente=produccion_pendiente)


@ventas.route('/nueva', methods=['GET', 'POST'])
@login_required
def nueva_venta():
    """Registrar nueva venta"""
    # Verificar si hay caja abierta
    caja_activa = CajaModel.query.filter_by(
        id_usuario=current_user.id_usuario,
        estado='Abierta'
    ).first()
    
    if not caja_activa:
        flash('Debe abrir la caja antes de registrar ventas', 'warning')
        return redirect(url_for('caja.index'))
    
    if request.method == 'POST':
        try:
            productos_ids = request.form.getlist('producto_id[]')
            cantidades = request.form.getlist('cantidad[]')
            metodo_pago = request.form.get('metodo_pago')
            
            if not productos_ids or not any(float(c) > 0 for c in cantidades):
                flash('Debe agregar al menos un producto con cantidad mayor a 0', 'error')
                return redirect(url_for('ventas.nueva_venta'))
            
            total = 0
            detalles = []
            
            for i, id_producto in enumerate(productos_ids):
                if i < len(cantidades):
                    cantidad = float(cantidades[i])
                    if cantidad <= 0:
                        continue
                    
                    producto = Producto.query.get(int(id_producto))
                    if producto:
                        subtotal = producto.precio * cantidad
                        total += subtotal
                        detalles.append({
                            'producto': producto,
                            'cantidad': cantidad,
                            'subtotal': subtotal
                        })
            
            if total <= 0:
                flash('El total de la venta debe ser mayor a 0', 'error')
                return redirect(url_for('ventas.nueva_venta'))
            
            # Crear venta
            venta = Venta(
                fecha=datetime.now(),
                total=total,
                metodo_pago=metodo_pago,
                id_usuario=current_user.id_usuario
            )
            db.session.add(venta)
            db.session.flush()
            
            # Crear detalles de venta y actualizar stock
            for detalle in detalles:
                detalle_venta = DetalleVenta(
                    cantidad=detalle['cantidad'],
                    subtotal=detalle['subtotal'],
                    id_venta=venta.id_venta,
                    id_producto=detalle['producto'].id_producto
                )
                db.session.add(detalle_venta)
                
                # Actualizar stock del producto
                detalle['producto'].stock_actual -= detalle['cantidad']
            
            # Actualizar caja
            caja_activa.monto_final = (caja_activa.monto_final or caja_activa.monto_inicial) + total
            
            db.session.commit()
            
            flash(f'Venta #{venta.id_venta} registrada exitosamente. Total: ${total:.2f}', 'success')
            return redirect(url_for('ventas.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error al registrar venta: {str(e)}', 'error')
            return redirect(url_for('ventas.nueva_venta'))
    
    # GET: mostrar formulario
    productos = Producto.query.filter_by(estado=True).order_by(Producto.nombre).all()
    return render_template('ventas/nueva_venta.html', productos=productos)


@ventas.route('/ver/<int:id>')
@login_required
def ver_venta(id):
    """Ver detalle de una venta"""
    venta = Venta.query.get_or_404(id)
    return render_template('ventas/ver_venta.html', venta=venta)


@ventas.route('/historial')
@login_required
def historial():
    """Historial de ventas"""
    desde = request.args.get('desde')
    hasta = request.args.get('hasta')
    
    query = Venta.query
    
    if desde:
        query = query.filter(Venta.fecha >= datetime.strptime(desde, '%Y-%m-%d'))
    if hasta:
        query = query.filter(Venta.fecha <= datetime.strptime(hasta, '%Y-%m-%d') + timedelta(days=1))
    
    ventas = query.order_by(Venta.fecha.desc()).all()
    total_general = sum(v.total for v in ventas)
    
    return render_template('ventas/historial.html', ventas=ventas, total_general=total_general, desde=desde, hasta=hasta)