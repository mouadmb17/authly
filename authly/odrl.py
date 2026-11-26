"""Translation between the AUTHLY workspace model and ODRL 2.2 (Turtle).

AUTHLY does not evaluate policies itself. This module only:
  * compiles stored people/resources/roles/grants/rules into an ODRL Set,
  * builds the ODRL Request and the State of the World for one access check,
  * interprets the Compliance Report returned by the ODRL Evaluator.

The final allow/deny is an AUTHLY interpretation of that report, because the
evaluator does not implement odrl:conflict. The strategy declared in the policy
(odrl:conflict odrl:prohibit) and the deny-by-default rule are applied here and
labelled as such in every result.
"""
import re
from datetime import datetime, timezone

ODRL = 'http://www.w3.org/ns/odrl/2/'
BASE = 'urn:authly:'
PREFIXES = """@prefix odrl: <http://www.w3.org/ns/odrl/2/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix sotw: <https://w3id.org/force/sotw#> .
@prefix temp: <http://example.com/request/> .
@prefix ex: <http://example.org/> .
"""
# Actions from the ODRL Common Vocabulary; anything else becomes an AUTHLY profile action.
ODRL_ACTIONS = {'read', 'modify', 'delete', 'distribute', 'archive', 'print', 'display', 'use',
                'reproduce', 'transfer', 'play', 'execute', 'derive', 'annotate', 'anonymize'}
PROFILE_ACTIONS = {'approve'}
ACTIONS = sorted(ODRL_ACTIONS | PROFILE_ACTIONS)
# Left operands that odrl-evaluator 0.6.0 can resolve. Others are reported Unsatisfied.
LEFT_OPERANDS = {
    'purpose': 'iri', 'spatial': 'iri', 'device': 'iri', 'payAmount': 'number', 'dateTime': 'datetime',
}
OPERATORS = {'eq', 'neq', 'lt', 'lteq', 'gt', 'gteq', 'isAnyOf', 'isNoneOf'}
ORDERED = {'lt', 'lteq', 'gt', 'gteq'}
SLUG = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')


def action_iri(action):
    if action in ODRL_ACTIONS:
        return ODRL + action
    return BASE + 'action:' + action


def iri(kind, key):
    return f'{BASE}{kind}:{key}'


def value_iri(operand, value):
    return f'{BASE}{operand}:{value}'


def ref(uri):
    return '<' + uri + '>'


def literal(text):
    return '"' + str(text).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ') + '"'


def iso(dt):
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def right_operand(operand, value):
    kind = LEFT_OPERANDS[operand]
    values = value if isinstance(value, list) else [value]
    out = []
    for v in values:
        if kind == 'iri':
            out.append(ref(value_iri(operand, v)))
        elif kind == 'number':
            out.append(literal(format(v, 'f') if isinstance(v, float) else v) + '^^xsd:decimal')
        else:
            out.append(literal(iso(datetime.fromisoformat(str(v).replace('Z', '+00:00')))) + '^^xsd:dateTime')
    return ', '.join(out)


def constraint_turtle(uri, rule):
    return (f'{ref(uri)} a odrl:Constraint ;\n    odrl:leftOperand odrl:{rule["left_operand"]} ;\n'
            f'    odrl:operator odrl:{rule["operator"]} ;\n    odrl:rightOperand {right_operand(rule["left_operand"], rule["value"])} .\n')


def applies(rule, action, resource):
    return rule['action'] in ('*', action) and rule['resource_type'] in ('*', resource['resource_type'])


def compile_policy(workspace, policy_id, resource_ids=None, at=None):
    """Return (turtle, rule_map). rule_map maps ODRL rule IRIs to AUTHLY records.

    resource_ids limits the rules to the requested targets (policy retrieval step);
    the full export uses None.
    """
    at = at or datetime.now(timezone.utc)
    people = {p['id']: p for p in workspace['people']}
    resources = {r['id']: r for r in workspace['resources']}
    roles = {r['id']: r for r in workspace['roles']}
    rules = [r for r in workspace['rules'] if r['enabled']]
    lines, extra, perms, prohibs, rule_map = [], [], [], [], {}
    for grant in sorted(workspace['grants'], key=lambda g: g['id']):
        person, resource, role = people.get(grant['person_id']), resources.get(grant['resource_id']), roles.get(grant['role_id'])
        if not (grant['enabled'] and person and resource and role and person['enabled'] and resource['enabled'] and role['enabled']):
            continue
        if resource_ids is not None and resource['id'] not in resource_ids:
            continue
        for action in role['actions']:
            uri = iri('permission', f'{grant["id"]}.{action}')
            body = [f'{ref(uri)} a odrl:Permission',
                    f'    odrl:assigner {ref(iri("party", "northwind"))}',
                    f'    odrl:assignee {ref(iri("person", person["id"]))}',
                    f'    odrl:action <{action_iri(action)}>',
                    f'    odrl:target {ref(iri("asset", resource["id"]))}']
            constraints = []
            if grant.get('expires_at'):
                c = iri('constraint', f'expiry.{grant["id"]}')
                extra.append(constraint_turtle(c, {'left_operand': 'dateTime', 'operator': 'lt', 'value': grant['expires_at']}))
                constraints.append(c)
            for rule in rules:
                if rule['kind'] == 'constraint' and applies(rule, action, resource):
                    constraints.append(iri('constraint', rule['id']))
            if constraints:
                body.append('    odrl:constraint ' + ', '.join(ref(c) for c in constraints))
            lines.append(' ;\n'.join(body) + ' .\n')
            perms.append(uri)
            rule_map[uri] = {'type': 'permission', 'grant_id': grant['id'], 'role_id': role['id'], 'role': role['name'],
                             'person_id': person['id'], 'resource_id': resource['id'], 'action': action,
                             'constraints': [c for c in constraints]}
    for rule in rules:
        if rule['kind'] == 'constraint':
            extra.append(constraint_turtle(iri('constraint', rule['id']), rule))
            continue
        targets = [r for r in resources.values() if r['enabled'] and rule['resource_type'] in ('*', r['resource_type'])
                   and (resource_ids is None or r['id'] in resource_ids)]
        if not targets:
            continue
        c = iri('constraint', rule['id'])
        extra.append(constraint_turtle(c, rule))
        for resource in sorted(targets, key=lambda r: r['id']):
            uri = iri('prohibition', f'{rule["id"]}.{resource["id"]}')
            body = [f'{ref(uri)} a odrl:Prohibition', f'    odrl:target {ref(iri("asset", resource["id"]))}']
            if rule['action'] != '*':
                body.append(f'    odrl:action <{action_iri(rule["action"])}>')
            body.append(f'    odrl:constraint {ref(c)}')
            lines.append(' ;\n'.join(body) + ' .\n')
            prohibs.append(uri)
            rule_map[uri] = {'type': 'prohibition', 'rule_id': rule['id'], 'rule': rule['name'], 'resource_id': resource['id'],
                             'action': rule['action'], 'constraints': [c]}
    head = [f'{ref(policy_id)} a odrl:Set',
            f'    dct:title {literal("Northwind Technologies access policy")}',
            f'    dct:issued {literal(iso(at))}^^xsd:dateTime',
            '    odrl:conflict odrl:prohibit']
    if perms:
        head.append('    odrl:permission ' + ', '.join(ref(p) for p in perms))
    if prohibs:
        head.append('    odrl:prohibition ' + ', '.join(ref(p) for p in prohibs))
    turtle = PREFIXES + '\n' + ' ;\n'.join(head) + ' .\n\n' + '\n'.join(lines) + '\n' + '\n'.join(dict.fromkeys(extra))
    return turtle, rule_map


def build_request(request_id, person, resource, action, context):
    perm = iri('request-permission', request_id)
    body = [f'{ref(perm)} a odrl:Permission',
            f'    odrl:assignee {ref(iri("person", person["id"]))}',
            f'    odrl:action <{action_iri(action)}>',
            f'    odrl:target {ref(iri("asset", resource["id"]))}']
    ctx = []
    for operand in ('purpose', 'spatial', 'device'):
        if context.get(operand):
            ctx.append(f'[ odrl:leftOperand odrl:{operand} ; odrl:operator odrl:eq ; odrl:rightOperand {ref(value_iri(operand, context[operand]))} ]')
    if resource.get('amount') is not None:
        ctx.append(f'[ odrl:leftOperand odrl:payAmount ; odrl:operator odrl:eq ; odrl:rightOperand {literal(resource["amount"])}^^xsd:decimal ]')
    if ctx:
        body.append('    sotw:context ' + ',\n        '.join(ctx))
    return (PREFIXES + f'\n{ref(iri("request", request_id))} a odrl:Request ;\n    odrl:permission {ref(perm)} .\n\n'
            + ' ;\n'.join(body) + ' .\n')


def build_state(at):
    return (PREFIXES + f'\n{ref(iri("sotw", "current"))} a ex:Sotw ;\n    ex:includes temp:currentTime .\n'
            f'temp:currentTime dct:issued {literal(iso(at))}^^xsd:dateTime .\n')


def interpret(report, rule_map):
    """AUTHLY decision derived from the evaluator's rule activation states."""
    active_perms, active_prohibs, rows = [], [], []
    for item in report.get('rules', []):
        meta = rule_map.get(item.get('rule'), {})
        row = {'rule': item.get('rule'), 'type': item.get('type'), 'activation': item.get('activation'),
               'premises': item.get('premises', []), 'authly': meta}
        rows.append(row)
        if item.get('activation') == 'Active':
            (active_perms if item.get('type') == 'PermissionReport' else active_prohibs if item.get('type') == 'ProhibitionReport' else []).append(row)
    if active_prohibs:
        decision, reason = 'deny', 'PROHIBITION_ACTIVE'
    elif active_perms:
        decision, reason = 'allow', 'PERMISSION_ACTIVE'
    else:
        decision, reason = 'deny', 'NO_ACTIVE_PERMISSION'
    return {'decision': decision, 'reason': reason, 'rules': rows,
            'active_permissions': [r['rule'] for r in active_perms],
            'active_prohibitions': [r['rule'] for r in active_prohibs],
            'interpretation': 'Interpretación de AUTHLY: aplica odrl:conflict odrl:prohibit (prevalece la prohibición) y denegación por defecto sobre los estados de activación que devuelve el motor ODRL Evaluator.'}
