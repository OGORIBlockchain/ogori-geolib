// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

interface ILocate {
    function locate(bytes32 plotId, int256 lat, int256 lon)
        external view returns (bool inside, uint256 distanceMetres, uint8 tier);
}

/**
 * @title LensParamRegistry
 * @notice Comparison baseline for the revision (v1.1.0): lens thresholds kept in on-chain
 *         storage, separate from plot registration, with grading by a view function.
 * @dev Adding a lens is one storage write; plots are registered once and are not touched.
 *      Grading costs no gas when called off-chain (eth_call) and commits no verdict, so the
 *      design records neither the plot version nor the implementation a verdict used.
 */
contract LensParamRegistry {
    struct Lens { uint16 greenMaxMetres; uint16 yellowMaxMetres; address setter; }
    mapping(bytes32 => Lens) public lenses;

    event LensSet(bytes32 indexed lensId, uint16 greenMaxMetres, uint16 yellowMaxMetres, address indexed setter);

    function setLens(bytes32 lensId, uint16 greenMaxMetres, uint16 yellowMaxMetres) external {
        require(greenMaxMetres <= yellowMaxMetres, "green > yellow");
        lenses[lensId] = Lens(greenMaxMetres, yellowMaxMetres, msg.sender);
        emit LensSet(lensId, greenMaxMetres, yellowMaxMetres, msg.sender);
    }

    /// @notice Tier (0 GREEN, 1 YELLOW, 2 RED) of a capture under a stored lens; view only.
    function grade(ILocate plots, bytes32 plotId, bytes32 lensId, int256 lat, int256 lon)
        external view returns (uint256 distanceMetres, uint8 tier)
    {
        Lens memory l = lenses[lensId];
        (, distanceMetres, ) = plots.locate(plotId, lat, lon);
        tier = distanceMetres <= l.greenMaxMetres ? 0 : (distanceMetres <= l.yellowMaxMetres ? 1 : 2);
    }
}
