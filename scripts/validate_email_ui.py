"""Recette Chromium réelle de la messagerie, exclusivement en mode simulation."""
from __future__ import annotations
import argparse
import os
import sys
from pathlib import Path
import httpx
from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from demo_full_platform import Browser, client_login, internal_login  # noqa: E402
from demo_browser_full import nav  # noqa: E402
from qa_platform_review import H, QA, platform_server, write_report  # noqa: E402
from windows_runtime import browser_executable  # noqa: E402


def tab(page,name):
    page.locator(f'[data-email-tab="{name}"]').click()


def run(qa,browser,server,captures):
    suffix='email-ui'
    client_email=f'client-{suffix}@example.test'
    with httpx.Client(base_url=server.base,headers=H,timeout=30,trust_env=False) as admin_api, \
         httpx.Client(base_url=server.base,headers=H,timeout=30,trust_env=False) as client_api:
        assert admin_api.post('/api/auth/login',json={'email':'recette@framatex.test','password':server.password}).status_code==200
        account=client_api.post('/api/client/register',json={'raison_sociale':'Client Messagerie Recette','nom_contact':'Contact Recette',
            'email':client_email,'telephone':'0600000000','adresse':'Adresse fictive','pays':'Maroc','password':server.password}).json()
        assert admin_api.patch(f"/api/admin/clients/{account['id']}/status",json={'status':'active'}).status_code==200
        assert client_api.post('/api/client/login',json={'email':client_email,'password':server.password}).status_code==200
        order=client_api.post('/api/client/order-requests',json={'article':'Costume email recette','quantite':120,
            'date_souhaitee':'2027-06-30','reference_client':'EMAIL-UI-1','status':'submitted'}).json()
        created=admin_api.post(f"/api/admin/client-order-requests/{order['id']}/launch")
        assert created.status_code==201,created.text
        launch_id=created.json()['launch']['id']
        uploaded=admin_api.post(f'/api/launches/{launch_id}/documents',data={'folder':'jaune','title':'Confirmation Client email',
            'doc_type':'Confirmation de commande'},files={'file':('confirmation-email.txt',b'Confirmation fictive autorisee','text/plain')})
        assert uploaded.status_code==201,uploaded.text;document=uploaded.json()
        assert admin_api.post(f"/api/documents/{document['id']}/reviews",json={'decision':'approved','comment':'Version autorisée pour le test email.'}).status_code==201
        shared=admin_api.post(f"/api/admin/clients/{account['id']}/shared-documents",json={'document_version_id':document['latest']['id'],
            'order_request_id':order['id'],'reason':'Partage explicite autorisé pour la recette email.'})
        assert shared.status_code==201,shared.text
    view=Browser(browser,server.base,1440,captures);page=view.page
    failures=[];page.on('requestfailed',lambda req:failures.append(req.url))
    try:
        internal_login(view,'recette@framatex.test',server.password)
        page.locator('.sidebar [data-view="messaging"]').click()
        expect(page.locator('h1')).to_contain_text('Messagerie')
        expect(page.locator('#email-compose-form')).to_be_visible()
        expect(page.locator('#email-mode-badge')).to_contain_text('simulation')
        page.select_option('#email-client',account['id'])
        expect(page.locator('#email-to')).to_have_value(client_email)
        page.select_option('#email-launch',launch_id)
        expect(page.locator('[name="email-attachment"]')).to_have_count(1)
        page.locator('[name="email-attachment"]').check()
        page.fill('#email-subject','Recette Chromium messagerie')
        page.fill('#email-body','Message de recette **fictif**. Aucun email réel ne doit être envoyé.')
        page.fill('#email-signature','Équipe FRAMATEX')
        page.locator('#email-preview').click()
        expect(page.locator('.modal .email-preview')).to_contain_text('Recette Chromium messagerie')
        page.locator('#email-preview-close').click()
        page.screenshot(path=str(captures/'1440-email-compose.png'),full_page=True)
        page.locator('#email-compose-form button[data-action="draft"]').click()
        expect(page.locator('#email-rows')).to_contain_text('Recette Chromium messagerie')
        qa.check('Messagerie Chromium','Rédaction, aperçu et brouillon par clics réels',True)

        page.locator('[data-email-edit]').first.click()
        expect(page.locator('#email-subject')).to_have_value('Recette Chromium messagerie')
        page.fill('#email-subject','Recette Chromium modifiée et simulée')
        page.locator('#email-compose-form button[data-action="send"]').click()
        # Le worker indépendant peut déplacer le message avant l'affichage de la file.
        expect(page.locator('#email-workspace h2')).to_contain_text('File d’attente')
        tab(page,'sent')
        expect(page.locator('#email-workspace h2')).to_contain_text('Envoyés')
        expect(page.locator('#email-rows')).to_contain_text('Recette Chromium modifiée et simulée',timeout=15000)
        expect(page.locator('#email-rows')).to_contain_text('Simulé')
        page.locator('[data-email-open]').first.click()
        # Libellé actuel du mode simulation (le message ne quitte jamais le poste).
        expect(page.locator('.modal')).to_contain_text('Traitement simulé : aucun email envoyé')
        expect(page.locator('.modal')).to_contain_text('confirmation-email.txt')
        page.locator('#email-detail-close').click()
        page.screenshot(path=str(captures/'1440-email-simulated.png'),full_page=True)
        qa.check('Messagerie Chromium','Modification, mise en file et traitement simulé',True)

        nav(page,'launches')
        page.fill('#ops-launch-filters input[name="q"]',order['request_number'])
        page.locator('#ops-launch-filters button[type="submit"]').click()
        page.locator('#ops-launch-results tr',has_text=order['request_number']).locator('[data-ops-target]').click()
        expect(page.locator('#ops-launch-summary')).to_contain_text(order['request_number'])
        page.locator('#dj-tab-communication').click()
        page.locator('[data-dj-module="communication:emails"]').click()
        page.locator('#mail-contact-client').click()
        expect(page.locator('#email-client')).to_have_value(account['id'])
        expect(page.locator('#email-to')).to_have_value(client_email)
        expect(page.locator('#email-launch')).to_have_value(launch_id)
        page.screenshot(path=str(captures/'1440-contact-client.png'),full_page=True)
        qa.check('Messagerie Chromium','Dossier Jaune : Contacter le client préremplit Client, adresse et commande',True)

        tab(page,'automations')
        rule=page.locator('[data-email-rule="client.order_accepted"]')
        expect(rule).not_to_be_checked();rule.click();expect(rule).to_be_checked()
        client_view=Browser(browser,server.base,1440,captures)
        try:
            client_login(client_view,client_email,server.password);cp=client_view.page
            cp.goto(server.base+'/espace-client#/demandes/nouvelle');cp.wait_for_selector('#request-form')
            cp.fill('#rq-article','Commande automatique email');cp.fill('#rq-ref','AUTO-EMAIL-UI');cp.fill('#rq-qty','75');cp.fill('#rq-date','2027-07-15')
            cp.locator('#request-form button.btn-primary[type=submit]').click();cp.wait_for_url(lambda url:'#/demandes/nouvelle' not in url)
            qa.check('Messagerie Chromium','Client : demande créée par saisies et clic réel',True)
        finally:client_view.close()
        nav(page,'clients');page.locator('[data-ops-request]',has_text='Commande automatique email').first.click()
        expect(page.locator('#cw-create-launch')).to_be_visible();page.locator('#cw-create-launch').click()
        expect(page.locator('#ops-launch-summary')).to_contain_text('AUTO-EMAIL-UI')
        page.locator('.sidebar [data-view="messaging"]').click();expect(page.locator('h1')).to_contain_text('Messagerie')
        tab(page,'sent');expect(page.locator('#email-rows')).to_contain_text('Commande',timeout=15000)
        expect(page.locator('#email-rows')).to_contain_text('Automatique')
        tab(page,'automations');rule=page.locator('[data-email-rule="client.order_accepted"]');rule.click();expect(rule).not_to_be_checked()
        qa.check('Messagerie Chromium','Événement Client → email automatique unique simulé, puis règle désactivée',True)
        tab(page,'settings')
        expect(page.locator('#email-workspace')).to_contain_text('Secret')
        expect(page.locator('#email-workspace')).not_to_contain_text(server.password)
        expect(page.locator('#email-workspace')).to_contain_text('simulation')
        page.locator('#email-suspend').click();expect(page.locator('#email-workspace')).to_contain_text('Suspendu')
        page.locator('#email-suspend').click();expect(page.locator('#email-workspace')).to_contain_text('Actif')
        page.screenshot(path=str(captures/'1440-email-settings.png'),full_page=True)
        qa.check('Messagerie Chromium','Paramètres masqués et suspension réversible',True)

        page.set_viewport_size({'width':390,'height':844});view.width=390
        tab(page,'compose');expect(page.locator('#email-compose-form')).to_be_visible();view.check_page('email-mobile')
        qa.check('Messagerie Chromium','Interface 390 px sans débordement horizontal',True)
        assert not view.errors and not failures,(view.errors,failures)
        qa.check('Messagerie Chromium','Aucune erreur JavaScript ou requête interrompue',True)
    finally:view.close()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    captures=args.output/'captures';captures.mkdir(parents=True,exist_ok=True);qa=QA()
    os.environ['FRAMATEX_EMAIL_MODE']='simulation';os.environ['FRAMATEX_EMAIL_AUTOMATION_ENABLED']='1'
    with platform_server(qa) as server,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=browser_executable(),headless=True)
        try:run(qa,browser,server,captures)
        finally:browser.close()
    return write_report(qa,args.output,'email-ui-results.json')


if __name__=='__main__':raise SystemExit(main())
