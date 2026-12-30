// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useState } from 'react';
import { Icon, IconName } from '@/common/icons';
import type { TFunction } from '@/lib/i18n';
import { useT } from '@/lib/i18n/provider';
import type { ProcessInfo } from '@/types/chat';

/**
 * The English stage labels the backend puts on the wire. `key` is the stable
 * identifier; the map is what gets passed through `t()`, so an unknown key
 * from a newer backend still shows the label it sent.
 */
const STAGE_LABEL_BY_KEY: Record<string, string> = {
	understand: 'Understanding the question',
	retrieve: 'Retrieving semantics and catalog',
	generate: 'Analyzing and writing SQL',
	validate: 'Validating the SQL',
	execute: 'Running the query',
	respond: 'Composing the answer',
	visualize: 'Building charts',
};

const formatSeconds = (ms: number): string => (Math.max(0, ms) / 1000).toFixed(1);

const formatStageDuration = (ms: number, t: TFunction): string =>
	ms >= 1000
		? t('{seconds} s', { seconds: formatSeconds(ms) })
		: t('{ms} ms', { ms: Math.max(0, Math.round(ms)) });

/**
 * "处理过程 · 共 12.4 秒" under a finished assistant answer, folded by
 * default; expanding shows each stage that actually happened with its own
 * duration. Purely presentational — it never triggers a request.
 */
export const ProcessDetails = ({ process }: { process: ProcessInfo }) => {
	const t = useT();
	const [open, setOpen] = useState(false);
	const seconds = formatSeconds(process.total_ms);

	return (
		<div className="mt-2 text-xs text-secondary">
			<button
				type="button"
				aria-expanded={open}
				onClick={() => setOpen((value) => !value)}
				className="inline-flex cursor-pointer items-center gap-1 rounded py-0.5 text-secondary transition-colors hover:text-heading"
			>
				<Icon
					name={open ? IconName.ChevronDown : IconName.ChevronRight}
					className="h-4 w-4 shrink-0"
					aria-hidden
				/>
				<span>{t('Process · {seconds}s', { seconds })}</span>
			</button>

			{open && (
				<ul className="mt-1.5 space-y-1 border-l border-divider pl-3">
					{process.stages.map((stage) => (
						<li
							key={stage.key}
							className="flex items-center justify-between gap-4 pl-1"
						>
							<span className="flex min-w-0 items-center gap-1.5">
								<span
									className="h-1.5 w-1.5 shrink-0 rounded-full bg-action"
									aria-hidden
								/>
								<span className="truncate">
									{t(STAGE_LABEL_BY_KEY[stage.key] ?? stage.label)}
								</span>
							</span>
							<span className="shrink-0 tabular-nums">
								{formatStageDuration(stage.duration_ms, t)}
							</span>
						</li>
					))}
				</ul>
			)}
		</div>
	);
};
