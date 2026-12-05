document.querySelectorAll('.floor-head').forEach((button) => {
  button.addEventListener('click', () => {
    const collapsed = button.parentElement.classList.toggle('collapsed');
    button.setAttribute('aria-expanded', String(!collapsed));
  });
});

document.querySelectorAll('.period-picker select').forEach((select) => {
  select.addEventListener('change', () => select.form.requestSubmit());
});

const paymentScanTrigger = document.querySelector('.payment-scan-trigger');
const paymentScanDialog = document.querySelector('#payment-scan-dialog');

if (paymentScanTrigger && paymentScanDialog instanceof HTMLDialogElement) {
  const progress = paymentScanDialog.querySelector('[data-scan-progress]');
  const progressFill = paymentScanDialog.querySelector('[data-scan-fill]');
  const progressPercent = paymentScanDialog.querySelector('[data-scan-percent]');
  const progressStatus = paymentScanDialog.querySelector('[data-scan-status]');
  const scanVisual = paymentScanDialog.querySelector('[data-scan-visual]');
  const scanResults = paymentScanDialog.querySelector('[data-scan-results]');
  const apartmentsToScan = Number(paymentScanDialog.dataset.scanCount) || 0;
  let scanFrame = 0;

  const updateScan = (timestamp, startedAt, duration) => {
    const ratio = Math.min((timestamp - startedAt) / duration, 1);
    const percent = Math.round(ratio * 100);
    const checkedApartments = Math.min(Math.ceil(ratio * apartmentsToScan), apartmentsToScan);

    if (progressFill instanceof HTMLElement) progressFill.style.width = `${percent}%`;
    if (progressPercent) progressPercent.textContent = `${percent}%`;
    if (progress instanceof HTMLElement) progress.setAttribute('aria-valuenow', String(percent));
    if (progressStatus) {
      progressStatus.textContent = ratio === 1
        ? `Analyse terminée · ${apartmentsToScan} appartement(s) vérifié(s)`
        : apartmentsToScan
          ? `Vérification des appartements ${checkedApartments}/${apartmentsToScan}…`
          : 'Analyse des paiements en cours…';
    }

    if (ratio < 1) {
      scanFrame = requestAnimationFrame((nextTimestamp) => updateScan(nextTimestamp, startedAt, duration));
    } else {
      if (scanVisual instanceof HTMLElement) scanVisual.hidden = true;
      if (scanResults instanceof HTMLElement) scanResults.hidden = false;
    }
  };

  paymentScanTrigger.addEventListener('click', () => {
    if (progressFill instanceof HTMLElement) progressFill.style.width = '0%';
    if (progressPercent) progressPercent.textContent = '0%';
    if (progress instanceof HTMLElement) progress.setAttribute('aria-valuenow', '0');
    if (progressStatus) progressStatus.textContent = 'Initialisation de l’analyse…';
    if (scanVisual instanceof HTMLElement) scanVisual.hidden = false;
    if (scanResults instanceof HTMLElement) scanResults.hidden = true;
    paymentScanDialog.showModal();

    const duration = Math.min(3500, Math.max(1500, apartmentsToScan * 70));
    scanFrame = requestAnimationFrame((timestamp) => updateScan(timestamp, timestamp, duration));
  });

  paymentScanDialog.querySelectorAll('[data-scan-close]').forEach((button) => {
    button.addEventListener('click', () => paymentScanDialog.close());
  });
  paymentScanDialog.addEventListener('close', () => cancelAnimationFrame(scanFrame));
  paymentScanDialog.addEventListener('click', (event) => {
    if (event.target === paymentScanDialog) paymentScanDialog.close();
  });
}

const bulkPaymentForm = document.querySelector('#bulk-payment-form');
const bulkPaymentDialog = document.querySelector('#bulk-payment-dialog');

if (bulkPaymentForm instanceof HTMLFormElement && bulkPaymentDialog instanceof HTMLDialogElement) {
  const apartmentCheckboxes = Array.from(document.querySelectorAll('[data-apartment-select]'));
  const floorActions = Array.from(document.querySelectorAll('[data-floor-payment-select]'));
  const selectionCount = bulkPaymentForm.querySelector('[data-selection-count]');
  const submitButton = bulkPaymentForm.querySelector('[data-bulk-submit]');
  const monthField = bulkPaymentForm.querySelector('input[name="month"]');
  const periodReady = monthField instanceof HTMLInputElement && monthField.value !== '0';

  const updateSelection = () => {
    const selectedCount = apartmentCheckboxes.filter((checkbox) => checkbox.checked).length;
    if (selectionCount) {
      selectionCount.textContent = `${selectedCount} appartement${selectedCount === 1 ? '' : 's'} sélectionné${selectedCount === 1 ? '' : 's'}`;
    }
    if (submitButton instanceof HTMLButtonElement) {
      submitButton.disabled = selectedCount === 0 || !periodReady;
    }
    if (selectedCount > 0 && !bulkPaymentDialog.open) {
      const activeElement = document.activeElement;
      bulkPaymentDialog.show();
      if (activeElement instanceof HTMLElement) activeElement.focus({ preventScroll: true });
    } else if (selectedCount === 0 && bulkPaymentDialog.open) {
      bulkPaymentDialog.close();
    }

    floorActions.forEach((action) => {
      const floorApartments = apartmentCheckboxes.filter(
        (checkbox) => checkbox.dataset.floor === action.dataset.floorPaymentSelect && !checkbox.disabled,
      );
      action.disabled = floorApartments.length === 0;
    });
  };

  const selectAllButton = bulkPaymentForm.querySelector('[data-select-all]');
  if (selectAllButton) {
    selectAllButton.addEventListener('click', () => {
      apartmentCheckboxes.forEach((checkbox) => {
        if (!checkbox.disabled) checkbox.checked = true;
      });
      updateSelection();
    });
  }

  const clearSelectionButton = bulkPaymentForm.querySelector('[data-clear-selection]');
  if (clearSelectionButton) {
    clearSelectionButton.addEventListener('click', () => {
      apartmentCheckboxes.forEach((checkbox) => {
        checkbox.checked = false;
      });
      updateSelection();
    });
  }

  apartmentCheckboxes.forEach((checkbox) => checkbox.addEventListener('change', updateSelection));
  bulkPaymentDialog.querySelector('[data-bulk-close]')?.addEventListener('click', () => bulkPaymentDialog.close());
  floorActions.forEach((action) => {
    action.addEventListener('click', () => {
      apartmentCheckboxes.forEach((checkbox) => {
        if (checkbox.dataset.floor === action.dataset.floorPaymentSelect && !checkbox.disabled) {
          checkbox.checked = true;
        }
      });
      updateSelection();
    });
  });

  updateSelection();
}

const bulkDeleteForm = document.querySelector('#bulk-delete-form');
const bulkDeleteDialog = document.querySelector('#bulk-delete-dialog');

if (bulkDeleteForm instanceof HTMLFormElement && bulkDeleteDialog instanceof HTMLDialogElement) {
  const deleteCheckboxes = Array.from(document.querySelectorAll('[data-delete-apartment-select]'));
  const deleteFloorActions = Array.from(document.querySelectorAll('[data-floor-delete-select]'));
  const deleteSelectionCount = bulkDeleteForm.querySelector('[data-delete-selection-count]');
  const deleteSubmitButton = bulkDeleteForm.querySelector('[data-delete-submit]');

  const updateDeleteSelection = () => {
    const selectedCount = deleteCheckboxes.filter((checkbox) => checkbox.checked).length;
    if (deleteSelectionCount) {
      deleteSelectionCount.textContent = `${selectedCount} appartement${selectedCount === 1 ? '' : 's'} sélectionné${selectedCount === 1 ? '' : 's'}`;
    }
    if (deleteSubmitButton instanceof HTMLButtonElement) {
      deleteSubmitButton.disabled = selectedCount === 0;
    }
    if (selectedCount > 0 && !bulkDeleteDialog.open) {
      const activeElement = document.activeElement;
      bulkDeleteDialog.show();
      if (activeElement instanceof HTMLElement) activeElement.focus({ preventScroll: true });
    } else if (selectedCount === 0 && bulkDeleteDialog.open) {
      bulkDeleteDialog.close();
    }

    deleteFloorActions.forEach((action) => {
      const floorApartments = deleteCheckboxes.filter(
        (checkbox) => checkbox.dataset.floor === action.dataset.floorDeleteSelect,
      );
      action.disabled = floorApartments.length === 0;
    });
  };

  bulkDeleteForm.querySelector('[data-delete-select-all]')?.addEventListener('click', () => {
    deleteCheckboxes.forEach((checkbox) => {
      checkbox.checked = true;
    });
    updateDeleteSelection();
  });
  bulkDeleteForm.querySelector('[data-delete-clear-selection]')?.addEventListener('click', () => {
    deleteCheckboxes.forEach((checkbox) => {
      checkbox.checked = false;
    });
    updateDeleteSelection();
  });
  bulkDeleteForm.querySelector('[data-delete-close]')?.addEventListener('click', () => bulkDeleteDialog.close());
  bulkDeleteForm.addEventListener('submit', (event) => {
    const selectedCount = deleteCheckboxes.filter((checkbox) => checkbox.checked).length;
    if (!window.confirm(`Supprimer définitivement les ${selectedCount} cotisation(s) sélectionnées ?`)) {
      event.preventDefault();
    }
  });

  deleteCheckboxes.forEach((checkbox) => checkbox.addEventListener('change', updateDeleteSelection));
  deleteFloorActions.forEach((action) => {
    action.addEventListener('click', () => {
      deleteCheckboxes.forEach((checkbox) => {
        if (checkbox.dataset.floor === action.dataset.floorDeleteSelect) {
          checkbox.checked = true;
        }
      });
      updateDeleteSelection();
    });
  });

  updateDeleteSelection();
}

const memberPdfButton = document.querySelector('.member-pdf-button');
const memberPdfDialog = document.querySelector('#member-pdf-dialog');

if (memberPdfButton instanceof HTMLAnchorElement && memberPdfDialog instanceof HTMLDialogElement) {
  const progress = memberPdfDialog.querySelector('[data-pdf-progress]');
  const progressFill = memberPdfDialog.querySelector('[data-pdf-progress-fill]');
  const progressPercent = memberPdfDialog.querySelector('[data-pdf-progress-percent]');
  const progressMessage = memberPdfDialog.querySelector('[data-pdf-progress-message]');
  const closeButton = memberPdfDialog.querySelector('[data-pdf-progress-close]');
  let animationFrame = 0;
  let completionTimer = 0;
  let pendingPdfUrl = null;
  let requestController = null;
  let loading = false;

  const cancelLoading = () => {
    loading = false;
    if (animationFrame) cancelAnimationFrame(animationFrame);
    animationFrame = 0;
    if (completionTimer) window.clearTimeout(completionTimer);
    completionTimer = 0;
    if (pendingPdfUrl) URL.revokeObjectURL(pendingPdfUrl);
    pendingPdfUrl = null;
    requestController?.abort();
    requestController = null;
  };

  const setProgress = (value) => {
    if (progress instanceof HTMLElement) progress.setAttribute('aria-valuenow', String(value));
    if (progressFill instanceof HTMLElement) progressFill.style.width = `${value}%`;
    if (progressPercent) progressPercent.textContent = `${value}%`;
  };

  const closeProgressDialog = () => {
    cancelLoading();
    if (memberPdfDialog.open) memberPdfDialog.close();
  };

  memberPdfButton.addEventListener('click', (event) => {
    event.preventDefault();
    if (loading) return;

    loading = true;
    memberPdfDialog.classList.remove('is-error');
    if (progressMessage) {
      progressMessage.textContent = 'Récupération des données depuis le serveur de Farouk Ghezali...';
    }
    setProgress(0);
    memberPdfDialog.showModal();

    const controller = new AbortController();
    requestController = controller;
    const startedAt = performance.now();
    let pdfBlob = null;
    let retrievedAt = 0;
    let retrievalFailed = false;

    fetch(memberPdfButton.href, {
      credentials: 'same-origin',
      headers: { Accept: 'application/pdf' },
      signal: controller.signal,
    })
      .then((response) => {
        if (!response.ok || !(response.headers.get('content-type') || '').toLowerCase().includes('application/pdf')) {
          throw new Error('The PDF request did not return a valid PDF.');
        }
        return response.blob();
      })
      .then((blob) => {
        pdfBlob = blob;
        retrievedAt = performance.now();
      })
      .catch(() => {
        if (!controller.signal.aborted) retrievalFailed = true;
      });

    const animateProgress = (timestamp) => {
      if (!loading) return;
      if (retrievalFailed) {
        loading = false;
        requestController = null;
        memberPdfDialog.classList.add('is-error');
        if (progressMessage) {
          progressMessage.textContent = 'Impossible de récupérer le PDF. Vérifiez votre connexion puis réessayez.';
        }
        return;
      }

      const elapsed = timestamp - startedAt;
      let value = Math.min(90, Math.floor((elapsed / 2200) * 90));
      if (pdfBlob && elapsed >= 2200) {
        const finalizationTime = timestamp - Math.max(startedAt + 2200, retrievedAt);
        value = 90 + Math.min(10, Math.floor((finalizationTime / 400) * 10));
      }
      setProgress(value);

      if (value === 100 && pdfBlob) {
        pendingPdfUrl = URL.createObjectURL(pdfBlob);
        completionTimer = window.setTimeout(() => {
          completionTimer = 0;
          if (!loading || !pendingPdfUrl) return;
          loading = false;
          requestController = null;
          const pdfUrl = pendingPdfUrl;
          pendingPdfUrl = null;
          memberPdfDialog.close();
          window.location.assign(pdfUrl);
          window.setTimeout(() => URL.revokeObjectURL(pdfUrl), 60000);
        }, 450);
        return;
      }

      animationFrame = requestAnimationFrame(animateProgress);
    };

    animationFrame = requestAnimationFrame(animateProgress);
  });

  closeButton?.addEventListener('click', closeProgressDialog);
  memberPdfDialog.addEventListener('cancel', (event) => {
    event.preventDefault();
    closeProgressDialog();
  });
}
