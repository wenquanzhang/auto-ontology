// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useState } from 'react';
import { StickyPageHeader } from '@/common/StickyPageHeader';
import { Text } from '@/common/Text';
import { TextVariant } from '@/enums/text';
import { Icon, IconName } from '@/common/icons';
import { useLanguage } from '@/lib/i18n/use-language';
import { useT } from '@/lib/i18n/provider';
import type { Locale } from '@/lib/i18n';

/**
 * Each language is named in itself (endonym), so the choice reads the same
 * whatever the current interface language is; only the description is translated.
 */
const LANGUAGE_OPTIONS: { value: Locale; label: string; description: string }[] = [
	{ value: 'en', label: 'English', description: 'Show the interface in English.' },
	{ value: 'zh', label: '中文', description: 'Show the interface in Simplified Chinese.' },
];

export const LanguageView = () => {
	const t = useT();
	const { locale, saving, changeLanguage } = useLanguage();
	const [error, setError] = useState<string | null>(null);

	const select = async (next: Locale) => {
		if (saving || next === locale) return;
		const result = await changeLanguage(next);
		setError(result.ok ? null : result.message);
	};

	return (
		// Same frame as the Themes page: 40px padding around a 900px column.
		<div className="h-full overflow-auto bg-surface-system p-10">
			<StickyPageHeader contentClassName="max-w-[900px]">
				<div className="flex items-center gap-2">
					<Icon name={IconName.Theme} className="h-6 w-6 shrink-0 text-body" />
					<Text as="h1" variant={TextVariant.PageTitle}>
						{t('Language')}
					</Text>
				</div>
			</StickyPageHeader>
			<div className="mx-auto max-w-[900px]">
				<p className="mb-5 text-sm leading-5 text-body">
					{t(
						'Language only affects interface text. Data, terms, descriptions and SQL are not translated.',
					)}
				</p>
				<div
					role="radiogroup"
					aria-label={t('Interface language')}
					className="grid max-w-[560px] grid-cols-1 gap-3"
				>
					{LANGUAGE_OPTIONS.map((option) => {
						const selected = option.value === locale;
						return (
							<button
								key={option.value}
								type="button"
								role="radio"
								aria-checked={selected}
								disabled={saving}
								onClick={() => {
									void select(option.value);
								}}
								className={`flex w-full items-center gap-3 rounded-[14px] border px-4 py-3 text-left transition-colors disabled:cursor-wait disabled:opacity-70 ${
									selected
										? 'border-action bg-action-selected'
										: 'border-divider bg-surface-default hover:bg-action-light-hover'
								}`}
							>
								<span
									aria-hidden="true"
									className={`flex size-[18px] shrink-0 items-center justify-center rounded-full border ${
										selected
											? 'border-action bg-action'
											: 'border-divider bg-surface-default'
									}`}
								>
									{selected ? (
										<span className="size-2 rounded-full bg-surface-default" />
									) : null}
								</span>
								<span className="min-w-0 flex-1">
									<span className="block text-sm leading-5 font-semibold text-heading">
										{option.label}
									</span>
									<span className="block text-xs leading-[18px] text-body">
										{t(option.description)}
									</span>
								</span>
							</button>
						);
					})}
				</div>
				{error ? (
					<p role="alert" className="mt-4 text-sm text-error-text">
						{t(error)}
					</p>
				) : null}
				{saving ? (
					<p className="mt-3 text-xs text-body" aria-live="polite">
						{t('Saving…')}
					</p>
				) : null}
			</div>
		</div>
	);
};
