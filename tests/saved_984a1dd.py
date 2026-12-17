"""Drafts saved by the build-up code of commit 984a1dd, the first version of the pay-basis change.

Each job was priced once with that commit's freebid package, and its state kept:

    IMPORTED: a remeasured import, shown at the issued quantity ($12,000.00 on the form)
    SPELLING: Neon's larger-measurement example with its measurement in m², shown at $12,598.00
"""

IMPORTED_JOB = {'id': 'job-imported',
 'paid': False,
 'markup_rate': '0',
 'sources': [],
 'optional_items': {},
 'buyer_fixed': {},
 'shared_costs': {},
 'takes_no_shared_cost': {},
 'items': {'1': {'allocation_id': 'i1',
                 'words': 'Lay bought footpath slabs',
                 'pay_quantity': '200',
                 'unit': 'm2',
                 'pay_basis': 'remeasured',
                 'included': True,
                 'price_basis': 'imported_all_in',
                 'imported_amount': '12000.00',
                 'activity': {'quantity': '240', 'unit': 'm2'}}}}
IMPORTED = {'job': 'job-imported', 'input_digest': '6deb1d6a7fbac53b7fbe7f38bab3515b40e890ab6c0932d40e5145aedc8a3cc2', 'terms': (('i1', 'dcea6e02344b9d1dd38a7b00cc37a8a3cda88125eecf895c0ba64f6953745a95'),), 'accepted': (), 'lists': (), 'offer': None}

SPELLING_JOB = {'id': 'job-pay-remeasured-larger',
 'paid': False,
 'markup_rate': '0.12',
 'sources': [],
 'items': {'1': {'allocation_id': 'p1',
                 'words': 'Lay painted footpath tiles',
                 'pay_quantity': '200',
                 'unit': 'm2',
                 'pay_basis': 'remeasured',
                 'included': True,
                 'price_basis': 'build_up',
                 'activity': {'quantity': '240', 'unit': 'm²', 'production_per_hour': '12'},
                 'resources': [{'id': 'crew',
                                'kind': 'hourly',
                                'count': '2',
                                'rate_per_hour': '35.00',
                                'burden_rate': '0.25'},
                               {'id': 'cutter',
                                'kind': 'hourly',
                                'count': '1',
                                'rate_per_hour': '22.50',
                                'burden_rate': '0'},
                               {'id': 'tiles', 'kind': 'material', 'rate': '36.25', 'waste_rate': '0.04'}]}},
 'optional_items': {},
 'buyer_fixed': {},
 'shared_costs': {},
 'takes_no_shared_cost': {'1': 'Single-line job with no shared costs.'}}
SPELLING = {'job': 'job-pay-remeasured-larger', 'input_digest': 'abc9c245835ee595e679838f79162a52b12f5acab117087b0b99c2ba230edb0f', 'terms': (('p1', 'f70e4b3f56d0d8faeed68897d55c9858ee82e9b8bc8446d4b4bfe070e2020f7e'),), 'accepted': (), 'lists': (), 'offer': None}
