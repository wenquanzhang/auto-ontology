// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { IconName } from '@/common/icons';
import { StatBox } from '@/components/dataPage/CatalogListParts';
import type { TermStatValues } from '@/types/termsListing';
import { useT } from '@/lib/i18n/provider';

const STATS: { key: keyof TermStatValues; label: string; icon: IconName }[] = [
	{ key: 'columnAttributes', label: 'Column Attributes', icon: IconName.Attributes },
	{ key: 'sqlAttributes', label: 'SQL Attributes', icon: IconName.CodeBracket },
	{ key: 'relatedTerms', label: 'Related Terms', icon: IconName.Connection },
];

/**
 * What a glossary card says about a term, in the same stat boxes the Data cards use: Column
 * Attributes, SQL Attributes and Related Terms, each an icon and title over its count.
 */
export const TermStats = ({ values }: { values: TermStatValues }) => {
	const t = useT();
	return (
		<div className="mt-3 grid grid-cols-3 gap-3">
			{STATS.map(({ key, label, icon }) => (
				<StatBox key={key} icon={icon} label={t(label)}>
					{values[key]}
				</StatBox>
			))}
		</div>
	);
};
