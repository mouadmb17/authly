"""Initial fictional dataset for Northwind Technologies (no real personal data).

Seeding only runs on an empty environment and never overwrites edits.
"""
from .store import now, encode

PEOPLE = [
    ('sara', 'Sara Vidal', 'Finanzas', 'Responsable de cuentas a pagar'),
    ('marc', 'Marc Puig', 'Finanzas', 'Analista financiero'),
    ('alex', 'Alex Morgan', 'Ingeniería', 'Ingeniero de plataforma'),
    ('omar', 'Omar Ruiz', 'Ingeniería', 'Desarrollador (contratista)'),
    ('elena', 'Elena Soto', 'Recursos Humanos', 'Técnica de nóminas'),
    ('bruno', 'Bruno Gil', 'Ventas', 'Gestor de cuentas'),
    ('laura', 'Laura Ferrer', 'Legal', 'Abogada corporativa'),
    ('ines', 'Inés Costa', 'Soporte', 'Agente de soporte'),
    ('joan', 'Joan Serra', 'Ingeniería', 'Desarrollador', False),
]
RESOURCES = [
    ('inv-2048', 'Factura INV-2048', 'invoice', 'Finanzas', 'confidential', 8400, 'Sara Vidal'),
    ('inv-3100', 'Factura INV-3100', 'invoice', 'Finanzas', 'confidential', 15000, 'Sara Vidal'),
    ('payroll-2026', 'Nóminas 2026', 'hr-record', 'Recursos Humanos', 'restricted', None, 'Elena Soto'),
    ('atlas-repo', 'Repositorio atlas-core', 'source-code', 'Ingeniería', 'internal', None, 'Alex Morgan'),
    ('prod-db', 'Base de datos de producción', 'database', 'Ingeniería', 'restricted', None, 'Alex Morgan'),
    ('crm', 'CRM de clientes', 'customer-data', 'Ventas', 'confidential', None, 'Bruno Gil'),
    ('contracts', 'Contratos de clientes', 'legal-document', 'Legal', 'confidential', None, 'Laura Ferrer'),
    ('handbook', 'Manual del empleado', 'document', 'Recursos Humanos', 'internal', None, 'Elena Soto'),
]
ROLES = [
    ('invoice-approver', 'Aprobador de facturas', ['read', 'approve'], 'Consulta y aprueba facturas'),
    ('finance-viewer', 'Consulta financiera', ['read'], 'Solo lectura de documentos financieros'),
    ('developer', 'Desarrollador', ['read', 'modify'], 'Lee y modifica código fuente'),
    ('db-operator', 'Operador de base de datos', ['read', 'modify'], 'Opera bases de datos'),
    ('payroll', 'Gestor de nóminas', ['read', 'modify'], 'Gestiona expedientes de nómina'),
    ('sales', 'Comercial', ['read', 'modify'], 'Gestiona datos de clientes'),
    ('legal', 'Asesoría jurídica', ['read', 'modify', 'distribute'], 'Gestiona y comparte contratos'),
    ('employee', 'Empleado', ['read'], 'Acceso de lectura general'),
]
GRANTS = [
    ('g-sara-2048', 'sara', 'invoice-approver', 'inv-2048', 'Responsable de cuentas a pagar', None),
    ('g-sara-3100', 'sara', 'invoice-approver', 'inv-3100', 'Responsable de cuentas a pagar', None),
    ('g-marc-2048', 'marc', 'finance-viewer', 'inv-2048', 'Conciliación mensual', None),
    ('g-alex-repo', 'alex', 'developer', 'atlas-repo', 'Equipo de plataforma', None),
    ('g-alex-db', 'alex', 'db-operator', 'prod-db', 'Guardia de producción', None),
    ('g-omar-repo', 'omar', 'developer', 'atlas-repo', 'Contrato hasta fin de año', '2026-12-31T23:59:59+00:00'),
    ('g-joan-repo', 'joan', 'developer', 'atlas-repo', 'Equipo de plataforma', None),
    ('g-elena-payroll', 'elena', 'payroll', 'payroll-2026', 'Gestión de nóminas', None),
    ('g-bruno-crm', 'bruno', 'sales', 'crm', 'Cartera de clientes', None),
    ('g-laura-contracts', 'laura', 'legal', 'contracts', 'Asesoría jurídica', None),
    ('g-ines-handbook', 'ines', 'employee', 'handbook', 'Acceso general', None),
    ('g-bruno-handbook', 'bruno', 'employee', 'handbook', 'Acceso general', None),
]
RULES = [
    ('approval-limit', 'Límite de aprobación de 10.000 €', 'constraint', 'payAmount', 'lteq', 10000, 'approve', 'invoice',
     'Las facturas solo se aprueban si el importe no supera 10.000 €.'),
    ('payroll-purpose', 'Nóminas solo para gestión de nómina', 'constraint', 'purpose', 'eq', 'payroll', '*', 'hr-record',
     'Los expedientes de nómina solo se usan con la finalidad de gestionar nóminas.'),
    ('managed-device-db', 'Base de datos solo desde equipos gestionados', 'prohibition', 'device', 'isNoneOf', ['managed'], '*', 'database',
     'Prohibido acceder a bases de datos desde un dispositivo que no esté gestionado por la empresa.'),
    ('crm-eu-only', 'Datos de clientes solo desde la UE', 'prohibition', 'spatial', 'isNoneOf', ['eu'], '*', 'customer-data',
     'Prohibido acceder a datos de clientes desde fuera de la Unión Europea.'),
    ('contract-sharing', 'Compartir contratos solo con finalidad legal', 'constraint', 'purpose', 'isAnyOf', ['legal-review', 'litigation'], 'distribute', 'legal-document',
     'Los contratos solo se distribuyen para revisión legal o litigios.'),
]
EU, US = {'spatial': 'eu', 'device': 'managed'}, {'spatial': 'us', 'device': 'managed'}
TESTS = [
    ('t01', 'Aprobar factura dentro del límite', 'sara', 'inv-2048', 'approve', {**EU, 'purpose': 'payment'}, 'allow'),
    ('t02', 'Aprobar factura por encima del límite', 'sara', 'inv-3100', 'approve', {**EU, 'purpose': 'payment'}, 'deny'),
    ('t03', 'Analista intenta aprobar una factura', 'marc', 'inv-2048', 'approve', EU, 'deny'),
    ('t04', 'Analista consulta una factura', 'marc', 'inv-2048', 'read', EU, 'allow'),
    ('t05', 'Desarrollador modifica el repositorio', 'alex', 'atlas-repo', 'modify', EU, 'allow'),
    ('t06', 'Operador accede a producción desde equipo gestionado', 'alex', 'prod-db', 'modify', EU, 'allow'),
    ('t07', 'Operador accede a producción desde equipo personal', 'alex', 'prod-db', 'modify', {'spatial': 'eu', 'device': 'unmanaged'}, 'deny'),
    ('t08', 'Acceso a producción sin información del dispositivo', 'alex', 'prod-db', 'read', {'spatial': 'eu'}, 'deny'),
    ('t09', 'Nóminas con finalidad de nómina', 'elena', 'payroll-2026', 'read', {**EU, 'purpose': 'payroll'}, 'allow'),
    ('t10', 'Nóminas con finalidad de marketing', 'elena', 'payroll-2026', 'read', {**EU, 'purpose': 'marketing'}, 'deny'),
    ('t11', 'Desarrollador intenta leer nóminas', 'alex', 'payroll-2026', 'read', {**EU, 'purpose': 'payroll'}, 'deny'),
    ('t12', 'Comercial accede al CRM desde la UE', 'bruno', 'crm', 'read', EU, 'allow'),
    ('t13', 'Comercial accede al CRM desde EE. UU.', 'bruno', 'crm', 'read', US, 'deny'),
    ('t14', 'Cuenta desactivada intenta leer el repositorio', 'joan', 'atlas-repo', 'read', EU, 'deny'),
    ('t15', 'Compartir contrato para un litigio', 'laura', 'contracts', 'distribute', {**EU, 'purpose': 'litigation'}, 'allow'),
    ('t16', 'Compartir contrato para marketing', 'laura', 'contracts', 'distribute', {**EU, 'purpose': 'marketing'}, 'deny'),
    ('t17', 'Empleado intenta borrar el manual', 'ines', 'handbook', 'delete', EU, 'deny'),
    ('t18', 'Contratista antes de la caducidad', 'omar', 'atlas-repo', 'read', {**EU, 'at': '2026-12-15T10:00:00+00:00'}, 'allow'),
    ('t19', 'Contratista después de la caducidad', 'omar', 'atlas-repo', 'read', {**EU, 'at': '2027-01-15T10:00:00+00:00'}, 'deny'),
    ('t20', 'Acción incluida: "use" no concedido, "read" sí', 'ines', 'handbook', 'use', EU, 'deny'),
]


def seed_workspace(store, environment='production'):
    scope = (store.tenant, environment)
    with store.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT 1 FROM objects WHERE tenant=? AND environment=? LIMIT 1', scope).fetchone():
            return False
        stamp = now().isoformat()
        meta = {'version': 1, 'updated_at': stamp, 'updated_by': 'Carga inicial'}

        def put(kind, doc):
            store.put(conn, scope, kind, {**doc, **meta})
        for row in PEOPLE:
            key, name, dept, title = row[:4]
            put('people', {'id': key, 'name': name, 'department': dept, 'title': title,
                           'email': f'{key}@northwind.example', 'enabled': row[4] if len(row) > 4 else True})
        for key, name, rtype, dept, cls, amount, owner in RESOURCES:
            put('resources', {'id': key, 'name': name, 'resource_type': rtype, 'department': dept, 'classification': cls,
                              'amount': amount, 'currency': 'EUR', 'owner': owner, 'enabled': True})
        for key, name, actions, desc in ROLES:
            put('roles', {'id': key, 'name': name, 'actions': actions, 'description': desc, 'enabled': True})
        for key, person, role, resource, reason, expires in GRANTS:
            put('grants', {'id': key, 'person_id': person, 'role_id': role, 'resource_id': resource, 'reason': reason,
                           'expires_at': expires, 'enabled': True})
        for key, name, kind, operand, op, value, action, rtype, desc in RULES:
            put('rules', {'id': key, 'name': name, 'kind': kind, 'left_operand': operand, 'operator': op, 'value': value,
                          'action': action, 'resource_type': rtype, 'description': desc, 'enabled': True})
        for key, name, person, resource, action, ctx, expected in TESTS:
            put('tests', {'id': key, 'name': name, 'person_id': person, 'resource_id': resource, 'action': action,
                          'context': ctx, 'expected': expected, 'description': '', 'enabled': True})
        put('requests', {'id': 'req-omar-db', 'person_id': 'omar', 'role_id': 'db-operator', 'resource_id': 'prod-db',
                         'reason': 'Migración de esquema del sprint 48', 'expires_at': '2026-12-20T18:00:00+00:00',
                         'status': 'pending', 'requested_by': 'Diego Torres', 'created_at': stamp, 'enabled': True})
        put('requests', {'id': 'req-bruno-contracts', 'person_id': 'bruno', 'role_id': 'employee', 'resource_id': 'contracts',
                         'reason': 'Consultar condiciones de renovación de un cliente', 'expires_at': None,
                         'status': 'pending', 'requested_by': 'Diego Torres', 'created_at': stamp, 'enabled': True})
        doc = {'id': 'seed', 'at': stamp, 'actor': 'Carga inicial', 'actor_role': 'system', 'kind': 'workspace.seeded',
               'outcome': 'ok', 'data': {'people': len(PEOPLE), 'resources': len(RESOURCES), 'tests': len(TESTS)}}
        conn.execute('INSERT INTO events(tenant, environment, at, kind, document) VALUES(?,?,?,?,?)', (*scope, stamp, doc['kind'], encode(doc)))
        return True
