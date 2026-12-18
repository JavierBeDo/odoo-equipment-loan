# Equipment Loans · módulo de Odoo 18

[![Tests](https://github.com/JavierBeDo/odoo-equipment-loan/actions/workflows/tests.yml/badge.svg)](https://github.com/JavierBeDo/odoo-equipment-loan/actions/workflows/tests.yml)
![Odoo 18.0](https://img.shields.io/badge/Odoo-18.0-714B67)
![License LGPL-3](https://img.shields.io/badge/license-LGPL--3-blue)

Módulo para saber **quién tiene cada equipo de la empresa y para cuándo debe devolverlo**.

En muchas pymes los portátiles, móviles y herramientas se prestan al equipo y se apuntan en un Excel o en la memoria de alguien, y un día nadie sabe dónde está el portátil. Este módulo lo lleva dentro de Odoo, enlazado con los empleados, y avisa cuando algo se retrasa.

![Lista de préstamos](docs/prestamos.png)

## Qué hace

- **Catálogo de equipos** con referencia interna, número de serie y categoría.
- **Estado del equipo:** en servicio, en mantenimiento o de baja. Solo se puede prestar lo que está en servicio, y no se puede mandar a mantenimiento algo que está prestado. Cada cambio queda en el historial.
- **Préstamos** con empleado, fecha de préstamo y de devolución, y un flujo *borrador → prestado → devuelto*.
- **Un equipo solo puede estar prestado a una persona a la vez**, y Odoo dice quién lo tiene.
- **Los préstamos vencidos salen en rojo**, con los días de retraso, y hay un filtro para verlos.
- **Aviso automático:** una acción programada diaria crea una tarea para el responsable de cada préstamo vencido (una sola vez) y la cierra cuando se devuelve el equipo.
- **Cada empleado ve solo lo suyo:** un menú *Mis equipos*, de solo lectura, con lo que tiene prestado. El equipo de gestión ve todos los préstamos.
- **Permisos por roles** (usuario y administrador), que salen en la ficha del usuario dentro de *Equipment Loans*.
- Historial (chatter) en cada préstamo y equipo. Traducido al español.

![Préstamo vencido](docs/prestamo-vencido.png)

![Estado del equipo](docs/equipo-estado.png)

![Mis equipos: lo que ve un empleado](docs/mis-equipos.png)

## Cómo probarlo

### Con Docker

```bash
docker compose run --rm odoo odoo -d demo -i equipment_loan --stop-after-init
docker compose up -d
```

Abre <http://localhost:8069> (base de datos `demo`, usuario `admin`, contraseña `admin`). Incluye datos de demostración: seis equipos (uno en mantenimiento) y cuatro préstamos, uno de ellos vencido.

### Sin Docker

Con Odoo 18 ya instalado, copia la carpeta `equipment_loan` a tus addons e instálalo:

```bash
./odoo-bin -d mi_base -i equipment_loan --addons-path=addons,/ruta/a/este/repo
```

## Tests

Hay 20 tests automáticos (flujo de préstamo, un equipo no se presta dos veces, estado del equipo, búsqueda de vencidos, acción programada sin duplicados, permisos y qué ve cada empleado...). Se ejecutan en cada `push` con GitHub Actions contra Odoo 18.0. En local:

```bash
./odoo-bin -d test -i equipment_loan --test-tags=equipment_loan --stop-after-init
```

## Estructura

```
equipment_loan/
├── models/        equipment.py, loan.py (flujo, restricciones, acción programada)
├── views/         listas, formularios, búsquedas y menús
├── security/      grupos (usuario / administrador), permisos y reglas de registro
├── data/          secuencia, tipo de actividad y acción programada
├── demo/          datos de demostración
├── tests/         tests automáticos
└── i18n/          traducción al español
```

## Estado

Hecho como proyecto de práctica con Odoo (Python, XML y PostgreSQL). Pendiente de publicar en Odoo Apps. Escrito para la versión 18.0.

## Autor

Javier Beltrán Domínguez · [Portfolio](https://javierbedo.github.io) · [GitHub](https://github.com/JavierBeDo)

Licencia LGPL-3.
