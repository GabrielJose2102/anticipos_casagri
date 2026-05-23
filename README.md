# 📦 Módulo de Gestión de Anticipos para Odoo 18

## 📄 1. Cabecera de Presentación

| Atributo | Detalle |
| :--- | :--- |
| **Nombre Técnico** | `anticipos` |
| **Nombre Comercial** | Gestión Integral de Anticipos (CxC / CxP) |
| **Autor** | **Ing. Gabriel Torrealba** (Software Engineer) |
| **Plataforma** | Odoo 18.0 (Community & Enterprise) |
| **Lenguajes** | Python, XML (Odoo Framework), XPath |
| **Orientación** | Contabilidad Financiera y Control de Ventas/Compras |

### 🎯 Problema que resuelve
Odoo nativamente maneja los pagos anticipados mediante conciliaciones manuales o facturas rectificativas que a veces confunden el flujo de ingresos/gastos reales. Este módulo automatiza el ciclo de vida del anticipo, asegurando que el dinero se registre correctamente en cuentas temporales y se traslade a cuentas por cobrar/pagar (CxC/CxP) solo cuando el pago es efectivo, evitando errores humanos y duplicidad de registros fiscales antes de tiempo.

---

## 🧠 2. Lógica de Negocio (Para Clientes)

Este módulo ha sido diseñado para empresas que requieren un **control estricto sobre el flujo de dinero adelantado** de sus clientes o hacia sus proveedores.

*   **Automatización de Asientos Puente:** Cuando usted recibe un pago por un anticipo, el sistema no solo registra el dinero, sino que genera un "Asiento Puente". Este movimiento contable limpia las cuentas temporales y pone el saldo a favor del contacto de forma inmediata.
*   **Visibilidad de Saldos:** En todo momento, el sistema le informará si un cliente tiene dinero a favor mientras usted está creando una factura nueva, permitiendo aplicar ese saldo con un solo clic.
*   **Soporte Multimoneda Inteligente:** Si su empresa trabaja con divisas (USD, EUR, etc.), el módulo detecta automáticamente la tasa de cambio y realiza las conversiones a moneda base de forma transparente, manteniendo la integridad de los balances financieros.
*   **Seguridad Contable:** Impide que los anticipos se mezclen con facturas normales, manteniendo los diarios contables organizados y fáciles de auditar.

---

## 💻 3. Explicación Técnica (Para Desarrolladores)

El módulo extiende el núcleo contable de Odoo mediante la herencia de `account.move` y `account.payment`.

### Puntos clave del desarrollo:

1.  **Herencia de Modelos:**
    *   `account.move`: Se añaden flags como `is_advance_document` y `is_advance_bridge` para segregar la lógica. Se implementa un método `_compute_advance_total_base` que maneja una lógica de "monedas débiles vs fuertes" para decidir si multiplica o divide por la tasa de cambio (`invoice_currency_rate`).
    *   `account.payment.register`: Se intercepta la creación del pago para forzar la tasa de cambio manual definida en el documento de anticipo, asegurando que no haya diferencias por fluctuación cambiaria entre la factura de anticipo y su pago.

2.  **Mecanismo de Asiento Puente:**
    *   El método `_create_advance_bridge_entry` es el motor del módulo. Detecta si es una factura de cliente (`out_invoice`) o proveedor (`in_invoice`), identifica la línea de ingreso/gasto y la netea contra la cuenta de `property_account_receivable_id` o `payable_id` del partner.
    *   Utiliza el objeto `Command` de Odoo 18 para la manipulación eficiente de líneas de asiento.

3.  **Interfaz Dinámica:**
    *   Se utiliza `get_view` para modificar el DOM de la vista en tiempo de ejecución, ocultando campos nativos de Odoo (como `vendor_bill_id`) cuando el documento es un anticipo.
    *   Uso de `xpath` con atributos `invisible` condicionales para simplificar la carga de datos (ej. ocultar la columna de producto en las líneas).

4.  **Integridad de Datos:**
    *   Implementa un `check` en el método `reconcile` para evitar que un usuario intente cruzar un anticipo con otro anticipo, lo cual rompería la cadena de valor contable.

---

## 🛠️ 4. Guía de Uso (Para Usuarios Funcionales)

### Paso 1: Configuración Inicial
1.  Vaya a **Contabilidad > Configuración > Diarios**.
2.  Cree o marque un diario de Ventas y uno de Compras como **"Es diario de anticipo"**.
3.  En **Configuración > Ajustes**, seleccione estos diarios en la sección "Anticipos". Esto asegura que los anticipos no se mezclen con sus facturas de venta diarias.

### Paso 2: Registro de un Anticipo
1.  Acceda al menú **Anticipos de Clientes** (o Proveedores).
2.  Cree un nuevo documento. Note que no necesita seleccionar un producto, solo una descripción y el monto.
3.  Confirme el documento. Al estar marcado como anticipo, Odoo aplicará las cuentas contables configuradas para este fin.

### Paso 3: Pago y Generación de Saldo
1.  Haga clic en **Registrar Pago**. Al completar el proceso, el sistema mostrará un botón inteligente llamado **"Asiento Puente"** en la parte superior derecha.
2.  Este asiento indica que el dinero ya está "disponible" para ser usado en facturas reales.

### Paso 4: Aplicación en Facturas Definitivas
1.  Cuando cree una factura de venta normal para el mismo cliente, aparecerá un banner azul informativo: *"Este contacto tiene X anticipo(s) disponible(s)"*.
2.  Haga clic en **"Habilitar para cruce"**.
3.  Ahora, en la sección de pagos en la parte inferior de la factura, podrá seleccionar el crédito del anticipo para restarlo del total a pagar.

### 💡 Ayuda Integrada
Dentro de cualquier documento de anticipo, encontrará un icono azul de **información (i)** al lado del número de documento. Al hacer clic, se desplegará una guía rápida interactiva dentro de Odoo.

---
*Desarrollado con estándares de alta calidad para la gestión financiera eficiente.*
**Copyright © 2024 - Ing. Gabriel Torrealba**