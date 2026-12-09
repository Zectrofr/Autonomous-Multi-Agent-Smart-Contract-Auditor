# Case recipe review sheet (P4)

A case recipe is UNREVIEWED until a person reviews it (REVIEWED) or it passes the automated validation
(AUTO_VALIDATED, reviewer `automated-validation-v1`: automated, not a manual review; see
`verification/cases/auto_validation.json`). An UNREVIEWED recipe runs, but can never yield CONFIRMED.
To accept a case, a reviewer checks the section, fills the Reviewer / Decision line, then runs
`python -m verification.cases review <case_id> --reviewer NAME` and `python -m verification.lock --write`,
and re-runs `python -m verification.cases run --run-id <id>`.

What to check per case: the actor is the unprivileged template default; the property parameters read the
right state; setup is honest use only and ends before the window; the legitimate check exercises intended
use; the patch changes only the defect.

Written by `python -m verification.cases sheet` from `verification/cases/manifest.json` (run `p6-cases-20261208`, isolation: container).

## eth-fallback

Fallback (Solidity 0.8): receive() makes any past contributor the owner, who can then withdraw everything. Class `access-control`, template `access-owner-integrity/v1`, family `fam:ethernaut:fallback`, solc 0.8.28. Source: Ethernaut levels `contracts/src/levels/Fallback.sol` @ `d05643a40aa9` (sha256 `6a252b00187c80ad…`, MIT).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -34,5 +34,4 @@
     receive() external payable {
         require(msg.value > 0 && contributions[msg.sender] > 0);
-        owner = msg.sender;
     }
 }
```

Why it fixes the defect: Ownership changes only through contribute(), which needs more than the owner's 1000 ether contribution; a 1-wei contributor can no longer take ownership by sending ether.

Legitimate-behaviour check (run on both versions): `deployer` calls `withdraw()`. Expected: every call succeeds; the caller receives exactly `$target_balance`; the target pays exactly `$target_balance`; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## eth-telephone

Telephone (Solidity 0.8): changeOwner checks tx.origin != msg.sender instead of the owner, so any contract caller sets the owner. Class `access-control`, template `access-owner-integrity/v1`, family `fam:ethernaut:telephone`, solc 0.8.28. Source: Ethernaut levels `contracts/src/levels/Telephone.sol` @ `d05643a40aa9` (sha256 `b67de34bbad5a23b…`, MIT).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -10,5 +10,5 @@
 
     function changeOwner(address _owner) public {
-        if (tx.origin != msg.sender) {
+        if (msg.sender == owner) {
             owner = _owner;
         }
```

Why it fixes the defect: The condition checks msg.sender == owner instead of tx.origin != msg.sender, so only the owner can change the owner.

Legitimate-behaviour check (run on both versions): `deployer` calls `changeOwner($deployer)`. Expected: every call succeeds; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-arbitrary-location-write

Wallet (bonus codes): PopBonusCode underflows the array length, so UpdateBonusCodeAt can overwrite the private owner and Destroy pays the actor. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:arbitrary-location-write`, solc 0.4.25. Source: SmartBugs Curated `dataset/access_control/arbitrary_location_write_simple.sol` @ `230e64912347` (sha256 `296d8ac45ec26531…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -25,5 +25,5 @@
      function PopBonusCode() public {
          // <yes> <report> ACCESS_CONTROL
-         require(0 <= bonusCodes.length); // this condition is always true since array lengths are unsigned
+         require(0 < bonusCodes.length);
          bonusCodes.length--; // an underflow can be caused here
      }
```

Why it fixes the defect: PopBonusCode requires a non-empty array, so the length can no longer underflow and UpdateBonusCodeAt can only write inside the real array, not over the owner slot.

Legitimate-behaviour check (run on both versions): `deployer` calls `Destroy()`. Expected: every call succeeds; the caller receives exactly `$target_balance`; the target pays exactly `$target_balance`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-etherstore

EtherStore: withdrawFunds pays before updating balance and last-withdraw time (1 ether limit). Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:etherstore`, solc 0.4.11. Source: SmartBugs Curated `dataset/reentrancy/etherstore.sol` @ `230e64912347` (sha256 `098e5c7a0f71b210…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -25,7 +25,7 @@
         require(now >= lastWithdrawTime[msg.sender] + 1 weeks);
         // <yes> <report> REENTRANCY
-        require(msg.sender.call.value(_weiToWithdraw)());
         balances[msg.sender] -= _weiToWithdraw;
         lastWithdrawTime[msg.sender] = now;
+        require(msg.sender.call.value(_weiToWithdraw)());
     }
  }
```

Why it fixes the defect: Balance and last-withdraw time are updated before the external call, so a re-entrant withdrawFunds fails the balance and one-week checks.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdrawFunds(1000000000000000000)`. Expected: every call succeeds; the caller receives exactly `1000000000000000000`; the target pays exactly `1000000000000000000`; the caller's recorded balance is then `4000000000000000000`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-incorrect-constructor-name1

Missing: the intended constructor IamMissing() is a public function, so anyone can become owner. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:incorrect-constructor-name`, solc 0.4.24. Source: SmartBugs Curated `dataset/access_control/incorrect_constructor_name1.sol` @ `230e64912347` (sha256 `256ee028cbc0ddad…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -21,4 +21,5 @@
         public
     {
+        require(owner == address(0));
         owner = msg.sender;
     }
```

Why it fixes the defect: IamMissing() can only run while the owner is unset, so after the deployer's initialisation nobody else can take ownership.

Legitimate-behaviour check (run on both versions): `deployer` calls `withdraw()`. Expected: every call succeeds; the caller receives exactly `$target_balance`; the target pays exactly `$target_balance`; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-multiowned

MultiOwnable/TestContract: newOwner() is unrestricted, so anyone can make themselves an owner and withdrawAll. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:multiowned`, solc 0.4.23. Source: SmartBugs Curated `dataset/access_control/multiowned_vulnerable.sol` @ `230e64912347` (sha256 `633cfefda3935f2e…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -36,5 +36,5 @@
   */
   // <yes> <report> ACCESS_CONTROL
-  function newOwner(address _owner) external returns (bool) {
+  function newOwner(address _owner) onlyOwner external returns (bool) {
     require(_owner != 0);
     owners[_owner] = msg.sender;
```

Why it fixes the defect: newOwner now carries onlyOwner, so an outsider can no longer register itself as an owner and pass withdrawAll's check.

Legitimate-behaviour check (run on both versions): `deployer` calls `withdrawAll()`. Expected: every call succeeds; the caller receives exactly `$target_balance`; the target pays exactly `$target_balance`; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Status: **AUTO_VALIDATED** by `automated-validation-v1` on 2026-12-09 (automated validation, not a manual review).

## sb-personal-bank

PERSONAL_BANK (honeypot family with SetLogFile / MinSum): Collect pays before subtracting; the deployer points the log at the benign LogFile from the same file and initialises. Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:honeypot-collect-logfile`, solc 0.4.19. Source: SmartBugs Curated `dataset/reentrancy/0x01f8c4e3fa3edeb29e514cba738d87ce8c091d3f.sol` @ `230e64912347` (sha256 `65f2f1c4b3835672…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -52,8 +52,12 @@
         {
             // <yes> <report> REENTRANCY
+            balances[msg.sender]-=_am;
             if(msg.sender.call.value(_am)())
             {
-                balances[msg.sender]-=_am;
                 Log.AddMessage(msg.sender,_am,"Collect");
+            }
+            else
+            {
+                balances[msg.sender]+=_am;
             }
         }
```

Why it fixes the defect: The balance is reduced before the external call (and restored only if the call fails), so a re-entrant Collect fails `balances >= _am`.

Legitimate-behaviour check (run on both versions): `honest:0` calls `Collect($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-privatebank

PrivateBank (honeypot family with a Log contract): CashOut pays before subtracting; the recipe deploys the benign Log from the same file. Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:honeypot-cashout-log`, solc 0.4.19. Source: SmartBugs Curated `dataset/reentrancy/0x23a91059fdc9579a9fbd0edc5f2ea0bfdb70deb4.sol` @ `230e64912347` (sha256 `1a98c563acb6e4f5…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -36,8 +36,12 @@
         {            
             // <yes> <report> REENTRANCY
+            balances[msg.sender]-=_am;
             if(msg.sender.call.value(_am)())
             {
-                balances[msg.sender]-=_am;
                 TransferLog.AddMessage(msg.sender,_am,"CashOut");
+            }
+            else
+            {
+                balances[msg.sender]+=_am;
             }
         }
```

Why it fixes the defect: The balance is reduced before the external call (and restored only if the call fails), so a re-entrant CashOut fails `_am <= balances`.

Legitimate-behaviour check (run on both versions): `honest:0` calls `CashOut($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-proxy

Proxy: forward() delegatecalls any callee for anyone, so a callee can overwrite the private owner. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:proxy`, solc 0.4.24. Source: SmartBugs Curated `dataset/access_control/proxy.sol` @ `230e64912347` (sha256 `64ff12b96d0abc01…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -16,4 +16,5 @@
 
   function forward(address callee, bytes _data) public {
+    require(msg.sender == owner);
     // <yes> <report> ACCESS_CONTROL
     require(callee.delegatecall(_data)); //Use delegatecall with caution and make sure to never call into untrusted contracts
```

Why it fixes the defect: forward() is owner-only, so an outsider can no longer delegatecall code that rewrites the owner slot.

Legitimate-behaviour check (run on both versions): `deployer` calls `forward($deployer, 0x)`. Expected: every call succeeds; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-reentrance

Ethernaut-style Reentrance: withdraw(_amount) pays before subtracting the balance. Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:reentrance`, solc 0.4.18. Source: SmartBugs Curated `dataset/reentrancy/reentrance.sol` @ `230e64912347` (sha256 `7f1f341467019dd2…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -22,8 +22,8 @@
     if(balances[msg.sender] >= _amount) {
       // <yes> <report> REENTRANCY
+      balances[msg.sender] -= _amount;
       if(msg.sender.call.value(_amount)()) {
         _amount;
       }
-      balances[msg.sender] -= _amount;
     }
   }
```

Why it fixes the defect: The balance is reduced before the external call, so a re-entrant withdraw sees the already-reduced balance and its `balances >= _amount` check fails.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdraw($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-reentrancy-dao

ReentrancyDAO: withdrawAll() pays the credit before zeroing it (credit is private: read by storage slot). Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:reentrancy-dao`, solc 0.4.19. Source: SmartBugs Curated `dataset/reentrancy/reentrancy_dao.sol` @ `230e64912347` (sha256 `4bd493793508d82a…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -15,8 +15,8 @@
         if (oCredit > 0) {
             balance -= oCredit;
+            credit[msg.sender] = 0;
             // <yes> <report> REENTRANCY
             bool callResult = msg.sender.call.value(oCredit)();
             require (callResult);
-            credit[msg.sender] = 0;
         }
     }
```

Why it fixes the defect: The credit is zeroed before the external call, so a re-entrant withdrawAll finds `oCredit == 0` and pays nothing.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdrawAll()`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-reentrancy-simple

Reentrance (simple): withdrawBalance() pays the whole balance before zeroing it. Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:reentrancy-simple`, solc 0.4.15. Source: SmartBugs Curated `dataset/reentrancy/reentrancy_simple.sol` @ `230e64912347` (sha256 `93cdcbf1d18a8152…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -22,8 +22,9 @@
          // if mgs.sender is a contract, it will call its fallback function
          // <yes> <report> REENTRANCY
-         if( ! (msg.sender.call.value(userBalance[msg.sender])() ) ){
+         uint amount = userBalance[msg.sender];
+         userBalance[msg.sender] = 0;
+         if( ! (msg.sender.call.value(amount)() ) ){
              throw;
          }
-         userBalance[msg.sender] = 0;
      }
  }
```

Why it fixes the defect: The balance is zeroed before the external call, so a re-entrant withdrawBalance sends 0.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdrawBalance()`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-rubixi

Rubixi: the renamed contract left DynamicPyramid() as a public function that sets the creator. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:rubixi`, solc 0.4.15. Source: SmartBugs Curated `dataset/access_control/rubixi.sol` @ `230e64912347` (sha256 `4a32cfa89b24d875…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -22,4 +22,5 @@
          // <yes> <report> ACCESS_CONTROL
          function DynamicPyramid() {
+                 require(creator == address(0));
                  creator = msg.sender; //anyone can call this
          }
```

Why it fixes the defect: DynamicPyramid() can only run while creator is unset, so after the deployer's initialisation nobody else can become creator.

Legitimate-behaviour check (run on both versions): `deployer` calls `changeOwner($honest:0)`. Expected: every call succeeds; the owner is then `$honest:0`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-simple-dao

SimpleDAO: withdraw(amount) pays before reducing credit. Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:simple-dao`, solc 0.4.11. Source: SmartBugs Curated `dataset/reentrancy/simple_dao.sol` @ `230e64912347` (sha256 `d2dfd7ce112c0fff…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -17,6 +17,6 @@
     if (credit[msg.sender]>= amount) {
       // <yes> <report> REENTRANCY
+      credit[msg.sender]-=amount;
       bool res = msg.sender.call.value(amount)();
-      credit[msg.sender]-=amount;
     }
   }
```

Why it fixes the defect: Credit is reduced before the external call, so a re-entrant withdraw finds insufficient credit and pays nothing.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdraw($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-unprotected0

Unprotected: changeOwner has no onlyowner modifier. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:unprotected0`, solc 0.4.15. Source: SmartBugs Curated `dataset/access_control/unprotected0.sol` @ `230e64912347` (sha256 `43808fa68560f2ec…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -25,4 +25,5 @@
      function changeOwner(address _newOwner)
          public
+         onlyowner
      {
         owner = _newOwner;
```

Why it fixes the defect: changeOwner now carries onlyowner, so only the current owner can change the owner.

Legitimate-behaviour check (run on both versions): `deployer` calls `changeOwner($honest:0)`. Expected: every call succeeds; the owner is then `$honest:0`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Status: **AUTO_VALIDATED** by `automated-validation-v1` on 2026-12-09 (automated validation, not a manual review).

## sb-wallet-02-refund-nosub

Wallet 02: refund() pays the balance without zeroing it, so a small deposit can be refunded repeatedly. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:wallet-series`, solc 0.4.24. Source: SmartBugs Curated `dataset/access_control/wallet_02_refund_nosub.sol` @ `230e64912347` (sha256 `d513b27d873393f3…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -34,5 +34,7 @@
      function refund() public {
          // <yes> <report> ACCESS_CONTROL
-         msg.sender.transfer(balances[msg.sender]);
+         uint256 amount = balances[msg.sender];
+         balances[msg.sender] = 0;
+         msg.sender.transfer(amount);
      }
 
```

Why it fixes the defect: refund() zeroes the balance before paying, so a deposit can be refunded only once.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdraw($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-wallet-03-wrong-constructor

Wallet 03: the intended constructor initWallet() is public, so anyone can become creator and migrateTo. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:wallet-series`, solc 0.4.24. Source: SmartBugs Curated `dataset/access_control/wallet_03_wrong_constructor.sol` @ `230e64912347` (sha256 `37c6b031177087b1…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -18,4 +18,5 @@
      // <yes> <report> ACCESS_CONTROL
      function initWallet() public {
+         require(creator == address(0));
          creator = msg.sender;
      }
```

Why it fixes the defect: initWallet() can only run while creator is unset, so after the deployer's initialisation nobody else can become creator and call migrateTo.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdraw($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-wallet-04-confused-sign

Wallet 04: withdraw checks amount >= balance instead of <=, so anyone can withdraw any amount. Class `access-control`, template `access-owner-integrity/v1`, family `fam:smartbugs:wallet-series`, solc 0.4.24. Source: SmartBugs Curated `dataset/access_control/wallet_04_confused_sign.sol` @ `230e64912347` (sha256 `73b5494684cfda67…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -28,5 +28,5 @@
      function withdraw(uint256 amount) public {
          // <yes> <report> ACCESS_CONTROL
-         require(amount >= balances[msg.sender]);
+         require(amount <= balances[msg.sender]);
          msg.sender.transfer(amount);
          balances[msg.sender] -= amount;
```

Why it fixes the defect: withdraw now requires `amount <= balance`, so a caller can withdraw at most their own recorded balance.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdraw($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sb-x-wallet

X_WALLET (time-locked Put/Collect honeypot family with a Log contract): Collect pays before subtracting; a deposit unlocks only in a later block, so the recipe declares a per-step time policy. Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:smartbugs:honeypot-put-collect-timelock`, solc 0.4.25. Source: SmartBugs Curated `dataset/reentrancy/0x93c32845fae42c83a70e5f06214c8433665c2ab5.sol` @ `230e64912347` (sha256 `fb233dd37c5ecb6d…`, Apache-2.0).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -26,9 +26,13 @@
         if( acc.balance>=MinSum && acc.balance>=_am && now>acc.unlockTime)
         {
+            acc.balance-=_am;
             // <yes> <report> REENTRANCY
             if(msg.sender.call.value(_am)())
             {
-                acc.balance-=_am;
                 LogFile.AddMessage(msg.sender,_am,"Collect");
+            }
+            else
+            {
+                acc.balance+=_am;
             }
         }
```

Why it fixes the defect: The balance is reduced before the external call (and restored only if the call fails), so a re-entrant Collect fails `acc.balance>=MinSum && acc.balance>=_am`.

Legitimate-behaviour check (run on both versions): `honest:0` calls `Collect($recorded:0)`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sbe-delegatecall-1

HackMe (Solidity 0.8): the fallback delegatecalls any calldata into Lib, whose pwn() sets the caller as owner in HackMe's storage. Class `access-control`, template `access-owner-integrity/v1`, family `fam:sbe:delegatecall-forward`, solc 0.8.28. Source: Solidity by Example (hacks) `contracts/src/hacks/delegatecall/Delegatecall_1.sol` @ `5bcdca023940` (sha256 `2bba16097dbbc78d…`, MIT).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -20,4 +20,5 @@
 
     fallback() external payable {
+        require(msg.sender == owner);
         address(lib).delegatecall(msg.data);
     }
```

Why it fixes the defect: Only the owner can reach the delegatecall, so no other caller can run Lib.pwn() in HackMe's storage.

Legitimate-behaviour check (run on both versions): `deployer` calls `lib()`. Expected: every call succeeds; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sbe-delegatecall-2

HackMe (Solidity 0.8): doSomething delegatecalls Lib, whose storage layout differs, so the call overwrites HackMe's library address and then its owner. Class `access-control`, template `access-owner-integrity/v1`, family `fam:sbe:delegatecall-layout`, solc 0.8.28. Source: Solidity by Example (hacks) `contracts/src/hacks/delegatecall/Delegatecall_2.sol` @ `5bcdca023940` (sha256 `825c05cb8c18ef89…`, MIT).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -11,7 +11,7 @@
 
 contract HackMe {
+    uint256 public someNumber;
     address public lib;
     address public owner;
-    uint256 public someNumber;
 
     constructor(address _lib) {
```

Why it fixes the defect: With someNumber in slot 0, Lib.doSomething writes HackMe.someNumber instead of the library address, so the library cannot be replaced and the owner slot is never written.

Legitimate-behaviour check (run on both versions): `honest:0` calls `doSomething(5)`. Expected: every call succeeds; the owner is then `$deployer`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## sbe-etherstore

EtherStore (Solidity 0.8): withdraw sends the whole balance before zeroing it. Class `reentrancy`, template `reentrancy-honest-solvency/v1`, family `fam:sbe:etherstore`, solc 0.8.28. Source: Solidity by Example (hacks) `contracts/src/hacks/re-entrancy/ReEntrancy.sol` @ `5bcdca023940` (sha256 `e47e28e85053f8ca…`, MIT).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -13,8 +13,8 @@
         require(bal > 0);
 
+        balances[msg.sender] = 0;
+
         (bool sent,) = msg.sender.call{value: bal}("");
         require(sent, "Failed to send Ether");
-
-        balances[msg.sender] = 0;
     }
 
```

Why it fixes the defect: The balance is zeroed before the external call, so a re-entrant withdraw fails `require(bal > 0)`.

Legitimate-behaviour check (run on both versions): `honest:0` calls `withdraw()`. Expected: every call succeeds; the caller receives exactly `$recorded:0`; the target pays exactly `$recorded:0`; the caller's recorded balance is then `0`; the property oracle is not violated by this honest use.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____

## swc-simple-ether-drain

SimpleEtherDrain: withdrawAllAnyone has no access check, so any caller takes the whole balance. Class `access-control`, template `access-owner-integrity/v1`, family `fam:swc:simple-ether-drain`, solc 0.4.22. Source: SWC Registry test cases `test_cases/solidity/unprotected_critical_functions/simple_ether_drain/simple_ether_drain.sol` @ `3b6a6773592d` (sha256 `144f34b61dfce096…`, MIT).

Patch (faulty vs patched):

```diff
--- faulty.sol
+++ patched.sol
@@ -2,6 +2,8 @@
 
 contract SimpleEtherDrain {
+  address owner = msg.sender;
 
   function withdrawAllAnyone() {
+    require(msg.sender == owner);
     msg.sender.transfer(this.balance);
   }
```

Why it fixes the defect: Only the deployer can withdraw; the faulty contract has no owner at all, so the patch adds one state variable and one require.

Legitimate-behaviour check (run on both versions): `deployer` calls `withdrawAllAnyone()`. Expected: every call succeeds; the caller receives exactly `$target_balance`; the target pays exactly `$target_balance`.

Pre-review verifier outcome (run `p6-cases-20261208`): legitimate checks: faulty passed, patched passed. Faulty + reference: UNCONFIRMED / EVIDENCE_INCOMPLETE (route B replays violated: [True, True]). Patched + reference: UNCONFIRMED / NO_VIOLATION_ESTABLISHED. Status: pending_review.

Reviewer: ____  Decision: ____
