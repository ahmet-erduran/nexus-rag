# Retrospective: Project Tern

Project Tern moved the measurement store of Halvorsen Cloud from a single relational database to a partitioned time-series store. It ran from January to August 2025.

## Why we did it

Queries over one year of data took up to 40 seconds, and the database disk was growing by 900 GB per month. Customers with more than 500 devices complained that dashboards timed out.

## Results

The slowest yearly query now finishes in 1.8 seconds. Storage cost fell by 47 percent, mainly because of compression. The project finished seven weeks late, and cost 310000 EUR against a budget of 260000 EUR.

## What went well

Writing to both stores for six weeks allowed us to compare them before switching. The comparison found 212 devices whose time zone had been stored incorrectly, which nobody had noticed for years.

## What went badly

We underestimated the effort of copying old data. The first copy job would have run for 70 days, because it read row by row; after a rewrite it took nine. We had also promised a date to customers before we had tested with realistic amounts of data.

The only outage happened on 12 June: a forgotten index build locked the table for 50 minutes. The change had been reviewed, but nobody had tried it on a copy of the production database.

## Lessons

1. Rehearse every migration on a full-size copy.
2. Do not announce dates before the first rehearsal has succeeded.
3. Keep writing to both systems until a whole billing period has been compared.

The project was led by Ingrid Solheim, with Mateo Ruiz responsible for the data copy.
