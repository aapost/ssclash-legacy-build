        ui.addNotification(null, E('p', _('List "%s" saved successfully.').format(filename)), 'success');
        // Saving and live application are independent: never misreport a saved file as lost.
        try {
            const status = await legacyRefreshLocalProviders();
            if (!status.total) {
                ui.addNotification(null, E('p', _('List saved; no active local rule-providers were found. Check the rule-providers configuration.')), 'warning');
            } else if (status.failed || status.skipped) {
                ui.addNotification(null, E('p', _('List saved. Local providers: %s updated, %s failed, %s skipped. Check Mihomo status.').format(status.ok, status.failed, status.skipped)), 'warning');
            } else {
                ui.addNotification(null, E('p', _('Local rule-providers updated: %s. Only configured lists take effect.').format(status.ok)), 'success');
            }
        } catch (err) {
            // Deliberately omit raw curl errors / config data from notifications.
            ui.addNotification(null, E('p', _('List saved, but live rule update is unavailable. Check whether Mihomo is running and its local controller is enabled.')), 'warning');
        }
