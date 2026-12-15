// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

/**
 * @title ContextRegistry
 * @notice Binds a field-evidence record to the interpretive context in force when it was
 *         captured: the digest of the plot boundary version and the digest of the geometry
 *         algorithm version. Together with the rule-set digest anchored by LensRegistry, these
 *         fix every input of a verdict, so a later audit can re-derive it exactly or declare
 *         that it rescored under a different context.
 * @dev Log-only, like LensRegistry: nothing is written to storage, so a binding cannot be
 *      withdrawn or edited, only followed by a later one. Submitter authorisation is left to
 *      clients, which check `submitter` against the evidence contract's enrolled accounts.
 */
contract ContextRegistry {
    event PlotVersionPublished(bytes32 indexed plotId, bytes32 indexed plotDigest, address indexed issuer, uint64 timestamp);
    event ContextBound(bytes32 indexed evidenceHash, bytes32 indexed plotDigest, bytes32 indexed algorithmDigest, address submitter, uint64 timestamp);

    /// @notice Anchor the digest of a canonicalised plot boundary version.
    function publishPlotVersion(bytes32 plotId, bytes32 plotDigest) external {
        emit PlotVersionPublished(plotId, plotDigest, msg.sender, uint64(block.timestamp));
    }

    /// @notice Bind one evidence record to the plot version and algorithm version in force.
    function bind(bytes32 evidenceHash, bytes32 plotDigest, bytes32 algorithmDigest) external {
        emit ContextBound(evidenceHash, plotDigest, algorithmDigest, msg.sender, uint64(block.timestamp));
    }

    /// @notice Bind a batch of evidence records captured under the same context.
    function bindBatch(bytes32[] calldata evidenceHashes, bytes32 plotDigest, bytes32 algorithmDigest) external {
        uint64 ts = uint64(block.timestamp);
        for (uint256 i = 0; i < evidenceHashes.length; i++) {
            emit ContextBound(evidenceHashes[i], plotDigest, algorithmDigest, msg.sender, ts);
        }
    }
}
