// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { entitySidePanel } from '@/common/SidePanel';
import type { SinglePageFormat } from '@/common/SinglePageView';
import { IconName } from '@/common/icons';
import { catalogNodeInfo } from '@/components/dataPage/catalog-node-utils';
import { getTableType } from '@/components/dataPage/get-table-type';
import {
	ComposerColumnType,
	ComposerSectionKind,
	DataModels,
	TreeFocusState,
} from '@/enums/datasources';
import type { Column, Database, Schema, Table } from '@/types/datasources';
import type { ComposerCertification, ComposerSection } from '@/types/composer-section';
import type { TagChip } from '@/types/tags';
import { isCatalogBranchLoadedForFocus } from '@/lib/data/catalog-branch-loaded';
import { fieldStatus } from '@/lib/certification';
import { entityOwnerSection } from '@/lib/owners';
import { entityTagsSection } from '@/lib/tags';
import { OwnerPermission, type Owner } from '@/types/owners';
import { sampleValuesEditable, sampleValuesReadOnlyHint } from '@/lib/column-types';
import type { TFunction } from '@/lib/i18n';

export type TreeResolved =
	| { type: TreeFocusState.NONE }
	| { type: TreeFocusState.LOADING }
	| { type: DataModels.DB; database: Database }
	| { type: DataModels.SCHEMA; database: Database; schema: Schema }
	| { type: DataModels.TABLE; database: Database; schema: Schema; table: Table }
	| {
			type: DataModels.COLUMN;
			database: Database;
			schema: Schema;
			table: Table;
			column: Column;
	  };

function splitFocusSegments(focusId: string): string[] {
	return focusId.split('|').filter((segment) => segment.length > 0);
}

function resolvePendingColumnFocus(focusId: string, databases: Database[]): TreeResolved {
	const segments = splitFocusSegments(focusId);
	if (segments.length !== 4) return { type: TreeFocusState.NONE };
	const databaseId = segments[0];
	if (!databaseId || !databases.some((database) => database.id === databaseId))
		return { type: TreeFocusState.NONE };
	if (isCatalogBranchLoadedForFocus(databases, focusId)) return { type: TreeFocusState.NONE };
	return { type: TreeFocusState.LOADING };
}

export function resolveTreeNode(focusId: string | null, databases: Database[]): TreeResolved {
	if (!focusId) return { type: TreeFocusState.NONE };
	const segments = splitFocusSegments(focusId);
	if (segments.length === 0) return { type: TreeFocusState.NONE };

	for (const database of databases) {
		if (segments[0] !== database.id) continue;
		if (segments.length === 1) return { type: DataModels.DB, database };

		for (const schema of database.schemas) {
			if (segments[1] !== schema.id) continue;
			if (segments.length === 2) return { type: DataModels.SCHEMA, database, schema };

			for (const table of schema.tables) {
				if (segments[2] !== table.id) continue;
				if (segments.length === 3)
					return { type: DataModels.TABLE, database, schema, table };

				for (const column of table.columns) {
					if (segments.length === 4 && segments[3] === column.id) {
						return { type: DataModels.COLUMN, database, schema, table, column };
					}
				}
			}
		}
	}

	if (segments.length === 4 && databases.some((database) => database.id === segments[0])) {
		return resolvePendingColumnFocus(focusId, databases);
	}

	return { type: TreeFocusState.NONE };
}

function baseCardsForEntity(
	t: TFunction,
	description: string,
	items: { label: string; value: string; icon?: IconName }[],
	certification?: ComposerCertification,
): ComposerSection[] {
	return [
		{
			type: ComposerSectionKind.TEXT_CARD,
			id: 'description',
			title: t('Description'),
			body: description,
			editable: true,
			certification,
		},
		{
			type: ComposerSectionKind.INFO_GRID,
			id: 'information',
			title: t('Information'),
			items,
		},
	];
}

/**
 * The page for whichever catalog node *focusId* names, built from the tree the
 * caller already holds.
 *
 * *tagOptions* is every tag that exists, which the picker on a table's or a
 * column's page offers; the other kinds carry no tags, so an empty list is the
 * right answer for a caller that knows the focus is one of those.
 */
export function buildTreeFocusPageFormat(
	focusId: string | null,
	databases: Database[],
	tagOptions: TagChip[] = [],
	owners: Owner[] = [],
	t: TFunction = (text) => text,
): SinglePageFormat {
	const resolvedFocus = resolveTreeNode(focusId, databases);

	if (resolvedFocus.type === TreeFocusState.LOADING) {
		const sections: ComposerSection[] = [
			{
				type: ComposerSectionKind.LOADING_PANEL,
				id: 'tree-focus-loading',
				message: t('Loading catalog details…'),
			},
		];
		return {
			sections,
			header: { header: { title: t('Loading…') } },
		};
	}

	if (resolvedFocus.type === TreeFocusState.NONE) {
		const sections: ComposerSection[] = [
			{
				type: ComposerSectionKind.TEXT_CARD,
				id: 'catalog-intro',
				title: t('Catalog'),
				body:
					databases.length === 0
						? t('No databases are available yet.')
						: t('Choose a database in the tree or pick one from the table below.'),
			},
		];
		if (databases.length > 0) {
			sections.push({
				type: ComposerSectionKind.DATA_TABLE,
				id: 'all-databases',
				title: t('Databases ({count})', { count: databases.length }),
				rowIdKey: 'id',
				columns: [
					{ key: 'name', label: t('Name') },
					{ key: 'schemas', label: t('Schemas') },
				],
				rows: databases.map((database) => ({
					id: database.id,
					name: database.name,
					schemas: String(database.num_of_schemas),
				})),
			});
		}
		return {
			sections,
			header: { header: { title: t('All Data'), icon: IconName.Database } },
		};
	}

	const sections: ComposerSection[] = [];

	switch (resolvedFocus.type) {
		case DataModels.DB: {
			const { database } = resolvedFocus;
			sections.push(
				...baseCardsForEntity(t, database.description ?? '', [
					{ label: t('Schemas'), value: String(database.schemas.length) },
				]),
			);
			sections.push({
				type: ComposerSectionKind.DATA_TABLE,
				id: 'child-schemas',
				title: t('Schemas ({count})', { count: database.schemas.length }),
				rowIdKey: 'id',
				columns: [
					{ key: 'name', label: t('Name') },
					{ key: 'tables', label: t('Tables') },
				],
				rows: database.schemas.map((schema) => ({
					id: schema.id,
					name: schema.schema_name,
					tables: String(schema.tables_count),
				})),
			});
			return {
				sections,
				header: {
					header: {
						title: database.name,
						icon: catalogNodeInfo[DataModels.DB].icon,
						entityId: database.id,
					},
				},
			};
		}
		case DataModels.SCHEMA: {
			const { database, schema } = resolvedFocus;
			sections.push(
				...baseCardsForEntity(t, schema.description ?? '', [
					{ label: t('Schema'), value: schema.schema_name },
					{ label: t('Database'), value: database.name },
					{ label: t('Tables'), value: String(schema.tables_count) },
				]),
			);
			sections.push({
				type: ComposerSectionKind.DATA_TABLE,
				id: 'child-tables',
				title: t('Tables ({count})', { count: schema.tables.length }),
				rowIdKey: 'id',
				columns: [
					{ key: 'name', label: t('Name') },
					{ key: 'columns', label: t('Columns') },
					{
						key: 'certification',
						label: t('Certification'),
						type: ComposerColumnType.CERTIFICATION,
					},
				],
				rows: schema.tables.map((table) => ({
					id: table.id,
					name: table.name,
					columns: String(table.columns_count),
					certification: fieldStatus(table.description_certified === true),
					owner_id: table.owner_id ?? '',
				})),
			});
			return {
				sections,
				header: {
					header: {
						title: schema.schema_name,
						icon: catalogNodeInfo[DataModels.SCHEMA].icon,
						entityId: schema.id,
					},
				},
				rightPanel: entitySidePanel({
					owner: entityOwnerSection(
						schema.owner_id,
						owners,
						OwnerPermission.catalog,
						undefined,
						t('Schema Owner'),
					),
					tags: entityTagsSection(schema.tags, tagOptions),
				}),
			};
		}
		case DataModels.TABLE: {
			const { database, table } = resolvedFocus;
			const tableInfo = catalogNodeInfo[getTableType(table.table_type)];
			const tableTypeLabel = tableInfo.title;
			sections.push(
				...baseCardsForEntity(
					t,
					table.description ?? '',
					[
						{ label: t('Type'), value: t(tableTypeLabel), icon: tableInfo.icon },
						{ label: t('Schema'), value: table.schema_name, icon: IconName.Schema },
						{
							label: t('Database'),
							value: table.database_name,
							icon: IconName.Database,
						},
						{
							label: t('Columns'),
							value: String(table.columns_count),
							icon: IconName.Column,
						},
					],
					{
						certified: table.description_certified === true,
						entity: { label: t('Table'), icon: IconName.Table },
					},
				),
			);
			sections.push({
				type: ComposerSectionKind.DATA_TABLE,
				id: 'child-columns',
				title: t('Columns ({count})', { count: table.columns.length }),
				rowIdKey: 'id',
				columns: [
					{
						key: 'data_type',
						label: t('Type'),
						type: ComposerColumnType.DATA_TYPE,
					},
					{ key: 'name', label: t('Name') },
					// Read-only comment from the source database, between Name and
					// Certification (confirmed layout, 2026-12-29 m10384).
					{
						key: 'source_comment',
						label: t('Field description'),
						truncate: true,
					},
					{
						key: 'certification',
						label: t('Certification'),
						type: ComposerColumnType.CERTIFICATION,
					},
					{ key: 'tags', label: t('Tags'), type: ComposerColumnType.TAGS },
				],
				rows: table.columns.map((column) => ({
					id: column.id,
					name: column.column_name,
					data_type: column.data_type?.trim() ? column.data_type : '—',
					source_comment: column.source_comment?.trim()
						? column.source_comment
						: '—',
					certification: fieldStatus(column.description_certified === true),
					tags: (column.tags ?? []).map((tag) => tag.name),
				})),
			});
			return {
				sections,
				header: {
					header: {
						title: table.name,
						subtitle: table.source_comment ?? undefined,
						icon: tableInfo.icon,
						entityId: table.id,
						status: fieldStatus(table.description_certified === true),
					},
				},
				rightPanel: entitySidePanel({
					owner: entityOwnerSection(
						table.owner_id,
						owners,
						OwnerPermission.catalog,
						undefined,
						t('Table Owner'),
					),
					tags: entityTagsSection(table.tags, tagOptions),
					exploration: {
						tableId: table.id,
						databaseId: database.id,
						tableName: table.name,
						tableType: table.table_type,
					},
				}),
			};
		}
		case DataModels.COLUMN: {
			const { column, database, table } = resolvedFocus;
			const samplesEditable = sampleValuesEditable(column.data_type);
			sections.push(
				{
					type: ComposerSectionKind.TEXT_CARD,
					id: 'description',
					title: t('Description'),
					body: column.description ?? '',
					editable: true,
					certification: {
						certified: column.description_certified === true,
						entity: { label: t('Column'), icon: IconName.Column },
					},
				},
				{
					type: ComposerSectionKind.TAG_LIST,
					id: 'sample_values',
					title: t('Sample Values'),
					values: Array.isArray(column.sample_values) ? column.sample_values : [],
					editable: samplesEditable,
					hint: samplesEditable
						? undefined
						: sampleValuesReadOnlyHint(column.data_type, t),
				},
				{
					type: ComposerSectionKind.INFO_GRID,
					id: 'information',
					title: t('Information'),
					items: [
						{ label: t('Column'), value: column.column_name, icon: IconName.Column },
						{
							label: t('Data Type'),
							value: column.data_type?.trim() ? column.data_type : '—',
							icon: IconName.Info,
						},
						{ label: t('Table'), value: column.table_name, icon: IconName.Table },
						{
							label: t('Position'),
							value: String(column.ordinal_position),
							icon: IconName.Description,
						},
					],
				},
			);
			return {
				sections,
				header: {
					header: {
						title: column.column_name,
						subtitle: column.source_comment ?? undefined,
						icon: catalogNodeInfo[DataModels.COLUMN].icon,
						entityId: column.id,
						status: fieldStatus(column.description_certified === true),
					},
				},
				rightPanel: entitySidePanel({
					owner: entityOwnerSection(
						table.owner_id,
						owners,
						OwnerPermission.catalog,
						false,
						t('Table Owner'),
					),
					tags: entityTagsSection(column.tags, tagOptions),
					// Exploration draws a column through its table, so the card opens that table.
					exploration: {
						tableId: table.id,
						databaseId: database.id,
						tableName: table.name,
						tableType: table.table_type,
					},
				}),
			};
		}
	}
}
