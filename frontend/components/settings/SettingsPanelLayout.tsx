// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { type ReactNode } from 'react';
import { SidePanelLayout } from '@/common/SidePanelLayout';
import { SettingsNav } from '@/components/settings/SettingsNav';
import { useT } from '@/lib/i18n/provider';

type SettingsPanelLayoutProps = {
	children: ReactNode;
};

export const SettingsPanelLayout = ({ children }: SettingsPanelLayoutProps) => {
	const t = useT();
	return (
		<SidePanelLayout
			panelAriaLabel={t('Settings sections')}
			expandAriaLabel={t('Expand settings menu')}
			collapseAriaLabel={t('Collapse settings menu')}
			panel={<SettingsNav />}
			collapsedPanel={<SettingsNav collapsed />}
			expandedWidthClass="w-[200px]"
			collapsedWidthClass="w-[33px]"
		>
			{/* The design system's System background behind every settings page. */}
			<div className="flex h-full min-h-0 min-w-0 flex-col bg-surface-system">{children}</div>
		</SidePanelLayout>
	);
};
