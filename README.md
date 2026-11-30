# **Schedule Field Service Visits from the Customer**

<img src="static/description/banner.png" width="100%" alt="Banner">

**Author**: [Ganemo](https://www.ganemo.com)

## Overview

**fsm_partner_schedule_visit** is an Odoo 19 module for Field Service teams. It adds a
**Schedule Visit** smart button on the contact form. The button opens a short dialog that creates
the Field Service task already filled in, one-time or recurring, without going through the full
task form.

It replaces the habit of adding a custom (Studio) button on each customer database to open the task
form with "Recurrent" ticked and the title pre-filled.

## Features

| Feature | Behavior |
|---|---|
| **Smart button on the contact** | **Schedule Visit**, visible to Field Service users. It shows the date of the next open visit of the customer (and of its contacts and addresses). |
| **Pre-filled title** | `<Customer> - Visit`, editable. |
| **Visit address** | The contact itself or one of the customer's contacts or addresses; the task partner is this address, so navigation and geofencing use it. Addresses of other customers are rejected. |
| **Project** | The first Field Service project of the company, as the native Field Service default. |
| **Technicians, start, duration** | The task is planned from *Start* to *Start + Duration*. |
| **Recurrence presets** | One-time visit, Every week, Every 2 weeks, Every month, or Custom (every N days/weeks/months/years), forever or until a date. It uses the **native task recurrence**: the next visit is created when the current one is closed. |
| **Several visits a week** | On weekly recurrences (every week, every 2 weeks, or custom in weeks) choose the days, e.g. Monday and Thursday. One dialog schedules one recurring visit per day, each with its own native recurrence, same address, technicians, duration and notes. The first visit of each day is the first such day from *Start*, at the same time. |
| **No surprise at confirmation** | If the project does not allow recurring tasks, the dialog says so before confirming: a Project administrator gets it enabled on schedule; anyone else is told to ask for it, and nothing is created. |
| **No duplicates by mistake** | If the customer already has recurring visits in progress, the dialog warns and opens them. |
| **Bilingual** | English + Spanish (`i18n/es.po`). |

## Configuration

Nothing to configure. Recurring visits need **Recurring Tasks** enabled on the Field Service project
(*Project → Configuration → Projects → Settings*). A Project administrator gets it enabled by the dialog on the
first recurring visit; any other user is warned before confirming.

## Usage

1. Open a contact and click **Schedule Visit** (Field Service users). The button shows the next open visit.
2. Check the pre-filled **Visit Address**, **Title** and **Project**; choose the **Technicians**, **Start** and
   **Duration**.
3. Choose the **Frequency**. On weekly frequencies tick the **days** (e.g. Mon and Thu); set **Repeat Until**.
4. Click **Schedule**: the task opens (several days: the list of the visits created). Closing a visit creates the
   next one with the same technicians and address.

## What it does not do

- It does not change the native task form, the recurrence engine or the planning views.
- It does not create several future visits at once: the native recurrence creates the next visit when
  the current one is done or cancelled.
- It does not tie the visits of the same week together: each chosen day is its own recurrence, closed
  and cancelled on its own.

## Producer product

Part of the Ganemo product **Seguimiento de visitas de Servicio de Campo** (with `fsm_my_tasks_today`,
`auto_cancel_fsm_task` and `fsm_reports`). Manual: `app-odoo/fsm-visit-tracking/manual.md` in Blenau
(repo `getGanemo/app-odoo-fsm-visit-tracking`).

## Manifest

- Version `19.0.1.0.0`, license OPL-1, price USD 69 (Odoo Apps).
- Depends on `industry_fsm` (Odoo Enterprise).
- Branches: `19-dev` (development) and `19.0` (stable, customer production).

## Cross-references

- Module convention (org, branches, path): `odoopartners/agent-stack/awac.yml#repos`
  (`module_convention`).
- Field Service configuration and technician flow: `ganemo/odoo-project/servicio-de-campo/` in Blenau
  (repo `getGanemo/docs-odoo-project`).
